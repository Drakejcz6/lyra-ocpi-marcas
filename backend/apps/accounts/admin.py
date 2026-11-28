"""Admin de accounts."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from apps.accounts.models import Role, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Admin OCPI con columna de rol y filtros por rol/estado."""

    list_display = ("username", "email", "role", "is_active", "last_login")
    list_filter = ("role", "is_active")
    fieldsets = (*(BaseUserAdmin.fieldsets or ()), ("Rol OCPI", {"fields": ("role",)}))
    add_fieldsets = (*(BaseUserAdmin.add_fieldsets or ()), ("Rol OCPI", {"fields": ("role",)}))


admin.site.site_header = "OCPI - Administración"
admin.site.site_title = "OCPI Admin"
admin.site.index_title = "Gestión del sistema de examen de marcas"

_ = Role  # conserva la importación para referencia documental
