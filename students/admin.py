from django.contrib import admin

from .models import Student, ParentProfile, StudentParent


class StudentParentInline(admin.TabularInline):
    model = StudentParent
    extra = 1
    can_delete = False
    autocomplete_fields = ["parent"]
    fields = (
        "parent",
        "relationship",
        "is_primary",
    )


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = (
        "student_no",
        "name",
        "gender",
        "school_name",
        "class_name",
        "status",
        "user",
    )

    list_filter = (
        "gender",
        "status",
        "school_name",
    )

    search_fields = (
        "student_no",
        "name",
        "school_name",
        "class_name",
        "phone",
    )

    readonly_fields = (
        "student_no",
        "created_at",
        "updated_at",
    )

    fieldsets = (
        (
            "学生基本资料",
            {
                "fields": (
                    "student_no",
                    "name",
                    "gender",
                    "birth_date",
                    "school_name",
                    "class_name",
                    "status",
                )
            },
        ),
        (
            "账号及联系方式",
            {
                "fields": (
                    "user",
                    "phone",
                    "emergency_contact",
                    "emergency_phone",
                )
            },
        ),
        (
            "其他信息",
            {
                "fields": (
                    "notes",
                    "created_at",
                    "updated_at",
                )
            },
        ),
    )

    inlines = [StudentParentInline]

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ParentProfile)
class ParentProfileAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "phone",
        "email",
        "user",
        "created_at",
    )

    search_fields = (
        "name",
        "phone",
        "email",
        "user__username",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
    )

    fields = (
        "user",
        "name",
        "phone",
        "email",
        "address",
        "notes",
        "created_at",
        "updated_at",
    )

    inlines = [StudentParentInline]

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(StudentParent)
class StudentParentAdmin(admin.ModelAdmin):
    list_display = (
        "student",
        "parent",
        "relationship",
        "is_primary",
        "created_at",
    )

    list_filter = (
        "relationship",
        "is_primary",
    )

    search_fields = (
        "student__student_no",
        "student__name",
        "parent__name",
        "parent__phone",
    )

    readonly_fields = ("created_at",)

    def has_delete_permission(self, request, obj=None):
        return False

