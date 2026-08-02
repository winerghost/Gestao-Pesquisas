from rest_framework.generics import RetrieveAPIView

from .models import User
from .serializers import UserProfileSerializer


class MeView(RetrieveAPIView):
    """GET /api/accounts/me/ — perfil do usuário autenticado e suas organizações."""

    serializer_class = UserProfileSerializer

    def get_object(self):
        return User.objects.prefetch_related("memberships__organization").get(
            pk=self.request.user.pk
        )
