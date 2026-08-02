"""
Upload, parse e streaming de linhas do arquivo de microdado (CSV/XLSX) —
ver CLAUDE.md > Módulo 2 > "Importação de arquivo", passos 1 a 4 do
pipeline. Usado tanto pelo preview (passo 5, stateless) quanto pelo
dry-run (passo 6, também stateless — o arquivo é reenviado a cada chamada).

Nada aqui persiste no banco nem em disco. Mapeamento de colunas e detecção
de códigos especiais vivem em services/dry_run.py; persistência do
ImportBatch ainda não existe (passo 7).
"""
import csv
import hashlib
import io
import os
from dataclasses import dataclass
from typing import Iterator, Optional
from zipfile import BadZipFile

import openpyxl
import pandas as pd
from django.conf import settings
from django.core.exceptions import ValidationError
from openpyxl.utils.exceptions import InvalidFileException

ALLOWED_EXTENSIONS = {".csv", ".xlsx"}
PREVIEW_ROW_LIMIT = 10
SNIFF_SAMPLE_BYTES = 8192
CSV_CHUNK_SIZE = 5000
XLSX_SIGNATURE = b"PK\x03\x04"


@dataclass
class ParsedStream:
    """
    columns: cabeçalho, na ordem do arquivo.
    rows: gerador de (row_number, dict coluna->valor). row_number começa em
    2 (linha 1 é o cabeçalho), consistente com o que aparece de fato na
    planilha/arquivo original — importante pro relatório de erros do
    dry-run apontar a linha certa.
    """

    columns: list
    encoding: Optional[str]
    separator: Optional[str]
    rows: Iterator


def compute_file_hash(uploaded_file):
    """
    SHA-256 do arquivo inteiro, lido em chunks (nunca tudo em memória de
    uma vez). Usado hoje só para reportar o hash no preview — o bloqueio de
    reimportação duplicada de fato (comparar contra lotes já importados)
    depende do ImportBatch, que só existe a partir do passo 7.
    """
    uploaded_file.seek(0)
    sha256 = hashlib.sha256()
    for chunk in iter(lambda: uploaded_file.read(65536), b""):
        sha256.update(chunk)
    uploaded_file.seek(0)
    return sha256.hexdigest()


def validate_extension(filename):
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationError(f"Extensão não suportada: '{ext or '(nenhuma)'}'. Use .csv ou .xlsx.")
    return ext


def validate_size(uploaded_file, max_size_mb=None):
    max_size_mb = settings.IMPORT_MAX_FILE_SIZE_MB if max_size_mb is None else max_size_mb
    max_bytes = max_size_mb * 1024 * 1024
    if uploaded_file.size > max_bytes:
        raise ValidationError(f"Arquivo excede o limite de {max_size_mb}MB.")


def validate_real_format(uploaded_file, ext):
    """
    MIME real: não confia só na extensão do nome do arquivo. .xlsx é um
    zip — confere a assinatura binária. .csv precisa ser texto — rejeita
    se a amostra inicial tiver bytes nulos (sinal de arquivo binário).
    """
    uploaded_file.seek(0)
    sample = uploaded_file.read(SNIFF_SAMPLE_BYTES)
    uploaded_file.seek(0)

    if ext == ".xlsx":
        if not sample.startswith(XLSX_SIGNATURE):
            raise ValidationError(
                "Arquivo .xlsx inválido: assinatura binária não confere (MIME real)."
            )
    else:
        if b"\x00" in sample:
            raise ValidationError(
                "Arquivo .csv inválido: contém bytes binários (MIME real não confere)."
            )


def detect_encoding(sample_bytes):
    """
    Heurística simples e previsível para o contexto real deste sistema
    (institutos brasileiros exportando de Excel/planilhas legadas):
    tenta UTF-8 primeiro, cai para cp1252 (superset de latin-1, cobre
    aspas curvas e outros caracteres do Windows) se não decodificar.
    Um detector estatístico genérico (chardet/charset-normalizer) erra
    justamente nesse caso comum, com poucos bytes acentuados numa amostra
    pequena — texto em pt-BR é ambíguo demais para detecção multi-idioma.
    """
    try:
        sample_bytes.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "cp1252"


def detect_separator(text_sample):
    try:
        dialect = csv.Sniffer().sniff(text_sample, delimiters=",;\t|")
        return dialect.delimiter
    except csv.Error:
        return ","


def _open_csv_stream(uploaded_file):
    uploaded_file.seek(0)
    raw = uploaded_file.read()
    uploaded_file.seek(0)

    encoding = detect_encoding(raw[:SNIFF_SAMPLE_BYTES])
    try:
        text_sample = raw[:SNIFF_SAMPLE_BYTES].decode(encoding)
    except (UnicodeDecodeError, LookupError):
        encoding = "cp1252"
        text_sample = raw[:SNIFF_SAMPLE_BYTES].decode(encoding, errors="replace")

    separator = detect_separator(text_sample)
    engine = "python" if len(separator) != 1 else "c"

    try:
        header_df = pd.read_csv(io.BytesIO(raw), encoding=encoding, sep=separator, nrows=0, engine=engine)
    except pd.errors.EmptyDataError:
        raise ValidationError("Arquivo CSV vazio ou sem cabeçalho.")
    columns = [str(c).lstrip("﻿") for c in header_df.columns]

    def _rows():
        try:
            reader = pd.read_csv(
                io.BytesIO(raw),
                encoding=encoding,
                sep=separator,
                dtype=str,
                keep_default_na=False,
                chunksize=CSV_CHUNK_SIZE,
                engine=engine,
            )
            row_number = 1
            for chunk in reader:
                for record in chunk.to_dict(orient="records"):
                    row_number += 1
                    yield row_number, record
        except pd.errors.ParserError as exc:
            raise ValidationError(f"Não foi possível interpretar o CSV: {exc}")

    return ParsedStream(columns=columns, encoding=encoding, separator=separator, rows=_rows())


def _open_xlsx_stream(uploaded_file):
    uploaded_file.seek(0)
    try:
        workbook = openpyxl.load_workbook(uploaded_file, read_only=True, data_only=True)
    except (BadZipFile, InvalidFileException, KeyError) as exc:
        raise ValidationError(f"Não foi possível abrir o arquivo .xlsx: {exc}")

    sheet = workbook.active
    rows_iter = sheet.iter_rows(values_only=True)
    header = next(rows_iter, ())
    columns = [str(c) if c is not None else "" for c in header]

    def _rows():
        row_number = 1
        try:
            for row in rows_iter:
                row_number += 1
                yield row_number, dict(zip(columns, row))
        finally:
            workbook.close()

    return ParsedStream(columns=columns, encoding=None, separator=None, rows=_rows())


def open_parsed_stream(uploaded_file, ext):
    return _open_csv_stream(uploaded_file) if ext == ".csv" else _open_xlsx_stream(uploaded_file)


def build_import_preview(uploaded_file, *, max_size_mb=None, max_columns=None, preview_rows=PREVIEW_ROW_LIMIT):
    max_columns = settings.IMPORT_MAX_COLUMNS if max_columns is None else max_columns

    ext = validate_extension(uploaded_file.name)
    validate_size(uploaded_file, max_size_mb)
    validate_real_format(uploaded_file, ext)

    file_hash = compute_file_hash(uploaded_file)
    stream = open_parsed_stream(uploaded_file, ext)

    if len(stream.columns) == 0:
        raise ValidationError("Arquivo sem colunas (cabeçalho vazio).")
    if len(stream.columns) > max_columns:
        raise ValidationError(f"Arquivo excede o limite de {max_columns} colunas.")

    preview = []
    row_count = 0
    for _row_number, record in stream.rows:
        if len(preview) < preview_rows:
            preview.append(record)
        row_count += 1

    return {
        "filename": uploaded_file.name,
        "size_bytes": uploaded_file.size,
        "file_hash": file_hash,
        "detected_format": "csv" if ext == ".csv" else "xlsx",
        "detected_encoding": stream.encoding,
        "detected_separator": stream.separator,
        "column_count": len(stream.columns),
        "columns": stream.columns,
        "row_count": row_count,
        "preview_rows": preview,
    }
