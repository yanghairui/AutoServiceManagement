from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.contrib.auth import update_session_auth_hash
from django.shortcuts import render, redirect
from django.views.decorators.http import require_POST

from .forms import UserLoginForm, UserPasswordChangeForm
from notifications.models import ParentNotification


ROLE_DASHBOARDS = {
    "admin": {
        "title": "系统管理员工作台",
        "description": "管理系统用户、基础资料、业务数据和系统运行。",
        "features": [
            "用户与角色管理",
            "车辆及司机管理",
            "学生与家长管理",
            "路线与出车管理",
            "系统日志与数据备份",
        ],
    },
    "dispatcher": {
        "title": "调度员工作台",
        "description": "负责车辆、路线、司机排班和日常出车调度。",
        "features": [
            "今日出车任务",
            "待安排出车任务",
            "车辆异常处理",
            "学生乘车安排",
            "通知与公告",
        ],
    },
    "hr": {
        "title": "人事管理员工作台",
        "description": "负责司机招聘、人事档案和驾驶证有效期管理。",
        "features": [
            "司机档案",
            "司机入职登记",
            "人事状态变更",
            "驾驶证到期提醒",
        ],
    },
    "student": {
        "title": "学生工作台",
        "description": "查看个人乘车安排、通知和提交反馈。",
        "features": [
            "我的上学安排",
            "我的放学安排",
            "乘车通知",
            "投诉与建议",
        ],
    },
    "parent": {
        "title": "家长工作台",
        "description": "查看关联孩子的乘车安排、通知和乘车情况。",
        "features": [
            "孩子乘车安排",
            "临时乘车变更申请",
            "请假申请",
            "乘车通知",
            "投诉与建议",
        ],
    },
    "service": {
        "title": "服务人员工作台",
        "description": "负责处理分配给自己的投诉、反馈和服务消息。",
        "features": [
            "待处理投诉",
            "处理中投诉",
            "服务消息",
            "处理历史",
        ],
    },
    "driver": {
        "title": "司机工作台",
        "description": "查看本人出车任务、乘车名单和登记出车情况。",
        "features": [
            "我的出车任务",
            "学生乘车名单",
            "学生上下车确认",
            "车辆异常上报",
            "出车历史",
        ],
    },
}


def login_view(request):
    if request.user.is_authenticated:
        if request.user.must_change_password:
            return redirect("change_password")
        return redirect("dashboard")

    form = UserLoginForm(request, data=request.POST or None)

    if request.method == "POST":
        if form.is_valid():
            user = form.get_user()

            if not user.is_active:
                messages.error(request, "该账号已停用，请联系系统管理员。")
                return render(
                    request,
                    "accounts/login.html",
                    {"form": form},
                )

            login(request, user)

            if user.must_change_password:
                return redirect("change_password")

            messages.success(request, f"欢迎回来，{user.username}！")
            return redirect("dashboard")

        messages.error(request, "用户名或密码错误，请重新输入。")

    return render(
        request,
        "accounts/login.html",
        {"form": form},
    )


@login_required
@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, "您已安全退出系统。")
    return redirect("login")


@login_required
def dashboard_view(request):
    user = request.user

    if user.must_change_password:
        return redirect("change_password")

    dashboard = ROLE_DASHBOARDS.get(user.role)

    if dashboard is None:
        raise PermissionDenied("当前账号角色无效，无法进入工作台。")

    return render(
        request,
        "accounts/dashboard.html",
        {
            "dashboard": dashboard,
            "role_label": user.get_role_display(),
            "unread_notification_count": (
                ParentNotification.objects.filter(
                    recipient=user,
                    is_read=False,
                ).count()
                if user.role == "parent"
                else 0
            ),
        },
    )


@login_required
def change_password_view(request):
    form = UserPasswordChangeForm(
        user=request.user,
        data=request.POST or None,
    )

    if request.method == "POST":
        if form.is_valid():
            user = form.save()
            user.must_change_password = False
            user.save(update_fields=["must_change_password"])

            update_session_auth_hash(request, user)

            messages.success(request, "密码修改成功。")
            return redirect("dashboard")

    return render(
        request,
        "accounts/change_password.html",
        {"form": form},
    )

