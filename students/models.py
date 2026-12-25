import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


def generate_student_no():
    year = timezone.localdate().year
    suffix = uuid.uuid4().int % 100000000
    return f"STU{year}{suffix:08d}"


class Student(models.Model):

    class Gender(models.TextChoices):
        MALE = "male", "男"
        FEMALE = "female", "女"

    class Status(models.TextChoices):
        ACTIVE = "active", "在读"
        SUSPENDED = "suspended", "暂时停读"
        GRADUATED = "graduated", "已毕业"
        LEFT = "left", "已离校"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="student_profile",
        verbose_name="关联学生账号",
    )

    student_no = models.CharField(
        max_length=20,
        unique=True,
        default=generate_student_no,
        editable=False,
        verbose_name="学生编号",
    )

    name = models.CharField(
        max_length=50,
        verbose_name="学生姓名",
    )

    gender = models.CharField(
        max_length=10,
        choices=Gender.choices,
        blank=True,
        verbose_name="性别",
    )

    birth_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="出生日期",
    )

    school_name = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="学校名称",
    )

    class_name = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="班级",
    )

    phone = models.CharField(
        max_length=20,
        blank=True,
        verbose_name="学生联系电话",
    )

    emergency_contact = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="紧急联系人",
    )

    emergency_phone = models.CharField(
        max_length=20,
        blank=True,
        verbose_name="紧急联系电话",
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
        verbose_name="学生状态",
    )

    parents = models.ManyToManyField(
        "ParentProfile",
        through="StudentParent",
        related_name="students",
        blank=True,
        verbose_name="关联家长",
    )

    notes = models.TextField(
        blank=True,
        verbose_name="备注",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="创建时间",
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="最后修改时间",
    )

    class Meta:
        verbose_name = "学生档案"
        verbose_name_plural = "学生档案"
        ordering = ["student_no"]

    def clean(self):
        super().clean()

        if self.user and self.user.role != "student":
            raise ValidationError({
                "user": "关联账号的角色必须是学生。"
            })

    def __str__(self):
        return f"{self.student_no} - {self.name}"


class ParentProfile(models.Model):

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="parent_profile",
        verbose_name="关联家长账号",
    )

    name = models.CharField(
        max_length=50,
        verbose_name="家长姓名",
    )

    phone = models.CharField(
        max_length=20,
        verbose_name="联系电话",
    )

    email = models.EmailField(
        blank=True,
        verbose_name="电子邮箱",
    )

    address = models.CharField(
        max_length=255,
        blank=True,
        verbose_name="联系地址",
    )

    notes = models.TextField(
        blank=True,
        verbose_name="备注",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="创建时间",
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="最后修改时间",
    )

    class Meta:
        verbose_name = "家长档案"
        verbose_name_plural = "家长档案"
        ordering = ["name"]

    def clean(self):
        super().clean()

        if self.user and self.user.role != "parent":
            raise ValidationError({
                "user": "关联账号的角色必须是家长。"
            })

    def __str__(self):
        return f"{self.name}（{self.phone}）"


class StudentParent(models.Model):

    class Relationship(models.TextChoices):
        FATHER = "father", "父亲"
        MOTHER = "mother", "母亲"
        GRANDFATHER = "grandfather", "祖父"
        GRANDMOTHER = "grandmother", "祖母"
        OTHER = "other", "其他监护人"

    student = models.ForeignKey(
        Student,
        on_delete=models.PROTECT,
        related_name="parent_links",
        verbose_name="学生",
    )

    parent = models.ForeignKey(
        ParentProfile,
        on_delete=models.PROTECT,
        related_name="student_links",
        verbose_name="家长",
    )

    relationship = models.CharField(
        max_length=20,
        choices=Relationship.choices,
        default=Relationship.OTHER,
        verbose_name="与学生关系",
    )

    is_primary = models.BooleanField(
        default=False,
        verbose_name="是否主要联系人",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="关联时间",
    )

    class Meta:
        verbose_name = "学生家长关联"
        verbose_name_plural = "学生家长关联"
        constraints = [
            models.UniqueConstraint(
                fields=["student", "parent"],
                name="unique_student_parent",
            )
        ]
        ordering = ["student", "parent"]

    def __str__(self):
        return f"{self.student.name} - {self.parent.name}"

