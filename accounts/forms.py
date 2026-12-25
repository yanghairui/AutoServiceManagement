from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm


class UserLoginForm(AuthenticationForm):
    username = forms.CharField(
        label="用户名",
        widget=forms.TextInput(attrs={
            "class": "form-input",
            "placeholder": "请输入用户名",
            "autofocus": True,
        }),
    )

    password = forms.CharField(
        label="密码",
        widget=forms.PasswordInput(attrs={
            "class": "form-input",
            "placeholder": "请输入密码",
        }),
    )


class UserPasswordChangeForm(PasswordChangeForm):
    old_password = forms.CharField(
        label="原密码",
        widget=forms.PasswordInput(attrs={"class": "form-input"}),
    )

    new_password1 = forms.CharField(
        label="新密码",
        widget=forms.PasswordInput(attrs={"class": "form-input"}),
    )

    new_password2 = forms.CharField(
        label="确认新密码",
        widget=forms.PasswordInput(attrs={"class": "form-input"}),
    )
