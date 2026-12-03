from django.contrib import admin

from accounts.models import AuthToken, User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ('email', 'name', 'public_id', 'is_staff', 'date_joined')
    search_fields = ('email', 'name', 'public_id')
    readonly_fields = (
        'public_id',
        'password',
        'date_joined',
        'last_login',
        'accepted_legal_at',
    )
    exclude = ('groups', 'user_permissions')


@admin.register(AuthToken)
class AuthTokenAdmin(admin.ModelAdmin):
    list_display = ('user', 'created_at')
    readonly_fields = ('user', 'key_hash', 'created_at')
