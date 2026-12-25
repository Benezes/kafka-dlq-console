from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create the initial admin user from environment variables"

    def handle(self, *args, **options):
        username = settings.DLQ_CONSOLE_ADMIN_USERNAME
        password = settings.DLQ_CONSOLE_ADMIN_PASSWORD
        if not password:
            raise CommandError("DLQ_CONSOLE_ADMIN_PASSWORD is required")
        user_model = get_user_model()
        user, created = user_model.objects.get_or_create(
            username=username,
            defaults={"is_staff": True, "is_superuser": True},
        )
        if created or not user.check_password(password):
            user.set_password(password)
            user.is_staff = True
            user.is_superuser = True
            user.save()
        self.stdout.write("admin ready")
