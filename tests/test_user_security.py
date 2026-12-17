"""
用户模块安全回归测试。

覆盖：
- 密码只写不回传、创建必需、安全哈希存储
- 管理员专属操作（CRUD/重置密码）的越权拦截
- 个人信息更新不可触碰管理字段（is_active）
- 管理员重置密码后已有token失效
- 角色更新复用 ROLE_CHOICES
"""

import pytest
from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token

User = get_user_model()


@pytest.mark.django_db
class TestPasswordWriteOnly:

    def test_user_serializer_does_not_expose_password(self, admin_client):
        response = admin_client.get('/api/auth/users/')
        results = response.data['data']['results']
        assert results
        for item in results:
            assert 'password' not in item

    def test_retrieve_does_not_expose_password(self, admin_client, test_user):
        response = admin_client.get(f'/api/auth/users/{test_user.id}/')
        assert response.status_code == 200
        assert 'password' not in response.data['data']

    def test_create_user_without_password_rejected(self, admin_client):
        response = admin_client.post('/api/auth/users/', {
            'username': 'nopass',
            'email': 'nopass@example.com',
            'role': 'tester'
        })
        assert response.status_code == 400

    def test_create_user_hashes_password(self, admin_client):
        response = admin_client.post('/api/auth/users/', {
            'username': 'hasheduser',
            'email': 'hashed@example.com',
            'password': 'plainpass123',
            'role': 'tester'
        })
        assert response.status_code == 201
        user = User.objects.get(username='hasheduser')
        assert user.password != 'plainpass123'
        assert user.check_password('plainpass123')

    def test_update_user_password_hashed_and_usable(self, admin_client):
        user = User.objects.create_user(
            username='upduser', password='oldpass123', email='upd@example.com'
        )
        response = admin_client.patch(f'/api/auth/users/{user.id}/', {'password': 'newpass456'})
        assert response.status_code == 200
        user.refresh_from_db()
        assert user.password != 'newpass456'
        assert user.check_password('newpass456')
        assert not user.check_password('oldpass123')


@pytest.mark.django_db
class TestAdminOnlyActions:

    def test_normal_user_cannot_create(self, authenticated_client):
        response = authenticated_client.post('/api/auth/users/', {
            'username': 'hacker',
            'password': 'hackpass123',
            'email': 'h@example.com',
            'role': 'admin'
        })
        assert response.status_code == 403
        assert not User.objects.filter(username='hacker').exists()

    def test_normal_user_cannot_update_other(self, authenticated_client, admin_user):
        response = authenticated_client.patch(
            f'/api/auth/users/{admin_user.id}/', {'is_active': False}
        )
        assert response.status_code == 403

    def test_normal_user_cannot_destroy(self, authenticated_client, admin_user):
        response = authenticated_client.delete(f'/api/auth/users/{admin_user.id}/')
        assert response.status_code == 403

    def test_normal_user_cannot_reset_password(self, authenticated_client, admin_user):
        response = authenticated_client.post(f'/api/auth/users/{admin_user.id}/reset_password/')
        assert response.status_code == 403

    def test_normal_user_cannot_update_role(self, authenticated_client, test_user):
        response = authenticated_client.patch(
            f'/api/auth/users/{test_user.id}/update_role/', {'role': 'admin'}
        )
        assert response.status_code == 403
        test_user.refresh_from_db()
        assert test_user.role == 'tester'

    def test_admin_can_create_update_destroy(self, admin_client):
        create = admin_client.post('/api/auth/users/', {
            'username': 'managed',
            'password': 'managed123',
            'email': 'm@example.com',
            'role': 'tester'
        })
        assert create.status_code == 201
        user_id = create.data['data']['id']

        update = admin_client.patch(f'/api/auth/users/{user_id}/', {'department': 'QA'})
        assert update.status_code == 200

        destroy = admin_client.delete(f'/api/auth/users/{user_id}/')
        assert destroy.status_code == 200
        assert not User.objects.filter(id=user_id).exists()


@pytest.mark.django_db
class TestProfileFieldScope:

    def test_profile_update_cannot_set_is_active(self, authenticated_client, test_user):
        response = authenticated_client.patch('/api/auth/users/profile/', {'is_active': False})
        assert response.status_code == 200
        test_user.refresh_from_db()
        assert test_user.is_active is True

    def test_profile_update_cannot_set_role(self, authenticated_client, test_user):
        response = authenticated_client.patch('/api/auth/users/profile/', {'role': 'admin'})
        assert response.status_code == 200
        test_user.refresh_from_db()
        assert test_user.role == 'tester'


@pytest.mark.django_db
class TestResetPasswordTokenInvalidation:

    def test_reset_password_invalidates_existing_token(self, admin_client):
        user = User.objects.create_user(
            username='resetuser', password='oldpass123', email='r@example.com'
        )
        token, _ = Token.objects.get_or_create(user=user)
        old_key = token.key

        response = admin_client.post(f'/api/auth/users/{user.id}/reset_password/')
        assert response.status_code == 200

        assert not Token.objects.filter(key=old_key).exists()

        # 旧token无法再认证
        client = admin_client.__class__()
        client.credentials(HTTP_AUTHORIZATION=f'Token {old_key}')
        assert client.get('/api/auth/users/profile/').status_code == 401

        # 新默认密码可登录
        login = client.__class__().post('/api/auth/users/login/', {
            'username': 'resetuser',
            'password': 'admin123'
        })
        assert login.status_code == 200


@pytest.mark.django_db
class TestUpdateRoleChoices:

    def test_update_role_accepts_valid_choice(self, admin_client, test_user):
        response = admin_client.patch(
            f'/api/auth/users/{test_user.id}/update_role/', {'role': 'tester_dev'}
        )
        assert response.status_code == 200
        test_user.refresh_from_db()
        assert test_user.role == 'tester_dev'

    def test_update_role_rejects_invalid_choice(self, admin_client, test_user):
        response = admin_client.patch(
            f'/api/auth/users/{test_user.id}/update_role/', {'role': 'super_admin'}
        )
        assert response.status_code == 400
        test_user.refresh_from_db()
        assert test_user.role == 'tester'
