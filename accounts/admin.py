from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (
    Application,
    CollegeProfile,
    CompanyProfile,
    Opportunity,
    StudentProfile,
    StudentReview,
    User,
)


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ('username', 'email', 'role', 'is_staff', 'is_superuser')
    fieldsets = UserAdmin.fieldsets + (
        ('AKcelerate', {'fields': ('role',)}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('AKcelerate', {'fields': ('email', 'role')}),
    )


@admin.register(CollegeProfile)
class CollegeProfileAdmin(admin.ModelAdmin):
    list_display = ('name', 'domain', 'status', 'user', 'created_at')
    list_filter = ('status',)
    search_fields = ('name', 'domain', 'user__email')
    readonly_fields = ('status',)


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'college', 'student_id', 'program', 'status', 'created_at')
    list_filter = ('status', 'college')
    search_fields = ('user__username', 'user__email', 'student_id', 'program', 'college__name')
    readonly_fields = ('status', 'reviewed_by', 'reviewed_at')


admin.site.register((CompanyProfile, Opportunity, Application, StudentReview))


