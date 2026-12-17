"""
User views.
"""

from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth import get_user_model
from utils.response import APIResponse
from utils.permissions import IsAdminUser

from .models import User as UserModel
from .serializers import (
    UserSerializer,
    UserRegisterSerializer,
    UserLoginSerializer,
    UserUpdateSerializer,
    ChangePasswordSerializer
)
from .services import UserService

User = get_user_model()

# 复用模型上的角色定义，避免硬编码导致口径漂移
VALID_ROLES = [choice[0] for choice in UserModel.ROLE_CHOICES]

# 管理员专属 action：普通用户不可越权执行用户管理操作
ADMIN_ACTIONS = ['list', 'create', 'update', 'partial_update', 'destroy', 'update_role', 'reset_password']


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.action in ['register', 'login']:
            return [AllowAny()]
        elif self.action in ADMIN_ACTIONS:
            return [IsAdminUser()]
        return [IsAuthenticated()]

    def get_serializer_class(self):
        if self.action == 'register':
            return UserRegisterSerializer
        elif self.action == 'login':
            return UserLoginSerializer
        elif self.action == 'profile':
            # 个人信息自助更新仅限个人资料字段，禁止is_active/role等管理字段
            return UserUpdateSerializer
        elif self.action == 'change_password':
            return ChangePasswordSerializer
        # 管理员create/update走UserSerializer：支持密码（只写、安全哈希）
        return UserSerializer

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        
        # 按用户名搜索
        username = request.query_params.get('username', None)
        if username:
            queryset = queryset.filter(username__icontains=username)
        
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return APIResponse.success({
                'results': serializer.data,
                'count': self.paginator.page.paginator.count,
                'next': self.paginator.get_next_link(),
                'previous': self.paginator.get_previous_link()
            })
        serializer = self.get_serializer(queryset, many=True)
        return APIResponse.success({
            'results': serializer.data,
            'count': len(serializer.data)
        })

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance)
        return APIResponse.success(serializer.data)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        self.perform_destroy(instance)
        return APIResponse.success(message='用户删除成功')

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return APIResponse.created(serializer.data, '用户创建成功')

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=request.method == 'PATCH')
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return APIResponse.success(serializer.data, '用户更新成功')

    @action(detail=False, methods=['post'], permission_classes=[AllowAny])
    def register(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        token = UserService.get_or_create_token(user)
        return APIResponse.created({
            'user': UserSerializer(user).data,
            'token': token
        }, '注册成功')

    @action(detail=False, methods=['post'], permission_classes=[AllowAny])
    def login(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        username = serializer.validated_data['username']
        password = serializer.validated_data['password']
        
        user = authenticate(request, username=username, password=password)
        if not user:
            return APIResponse.error('用户名或密码错误', 400)
        
        if not user.is_active:
            return APIResponse.error('账号已被禁用', 403)
        
        login(request, user)
        token = UserService.get_or_create_token(user)
        
        return APIResponse.success({
            'user': UserSerializer(user).data,
            'token': token
        }, '登录成功')

    @action(detail=False, methods=['post'])
    def logout(self, request):
        UserService.delete_token(request.user)
        logout(request)
        return APIResponse.success(message='退出成功')

    @action(detail=False, methods=['get', 'put', 'patch'])
    def profile(self, request):
        if request.method in ['PUT', 'PATCH']:
            serializer = UserUpdateSerializer(request.user, data=request.data, partial=request.method == 'PATCH')
            serializer.is_valid(raise_exception=True)
            serializer.save()
            # 返回完整用户数据，保持原有响应结构
            return APIResponse.success(UserSerializer(request.user).data, '个人信息更新成功')
        serializer = UserSerializer(request.user)
        return APIResponse.success(serializer.data)

    @action(detail=False, methods=['post'])
    def change_password(self, request):
        serializer = self.get_serializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        UserService.update_user_password(request.user, serializer.validated_data['new_password'])
        return APIResponse.success(message='密码修改成功')

    @action(detail=True, methods=['patch'], permission_classes=[IsAdminUser])
    def update_role(self, request, pk=None):
        user = self.get_object()
        role = request.data.get('role')
        if role not in VALID_ROLES:
            return APIResponse.error('无效的角色', 400)
        user.role = role
        user.save()
        return APIResponse.success(UserSerializer(user).data, '角色更新成功')
    
    @action(detail=True, methods=['post'], permission_classes=[IsAdminUser])
    def reset_password(self, request, pk=None):
        user = self.get_object()
        # 重置密码为默认密码 admin123
        user.set_password('admin123')
        user.save()
        # 密码已变更：使该用户已有token失效，强制重新登录
        UserService.delete_token(user)
        return APIResponse.success(message='密码重置成功')
