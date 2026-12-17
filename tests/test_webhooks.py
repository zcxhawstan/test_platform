"""CI webhook 触发链路测试：签名验证、事件解析、规则匹配、任务触发"""
import hashlib
import hmac
import json
from datetime import timedelta

import pytest
from django.test import TestCase, Client
from django.utils import timezone
from rest_framework.test import APIClient

from automation.models import (WebhookConfig, WebhookDelivery, AutomationTask,
                               Environment, ExecutionHistory)
from automation.webhooks import (_verify_github_signature, _normalize_repo_url,
                                 _parse_github_event, _parse_gitlab_event)
from django.contrib.auth import get_user_model

User = get_user_model()

from unittest.mock import patch

@pytest.fixture(autouse=True)
def isolate_execution_network():
    # 验证事件入库与触发上下文，不连接真实 SSH 或外部仓库。
    with patch('automation.tasks.execute_task_on_remote', return_value=(True, '', '')), \
         patch('automation.local_git.LocalGitService.clone_or_pull_local', return_value=(False, 'test fixture')), \
         patch('automation.tasks.generate_allure_report.delay'):
        yield

SECRET = 'test-webhook-secret'


def github_push_payload(branch='main', sha='abc123def456'):
    return {
        'ref': f'refs/heads/{branch}',
        'after': sha,
        'repository': {'clone_url': 'https://github.com/team/repo.git',
                       'html_url': 'https://github.com/team/repo'},
        'pusher': {'name': 'dev1'},
    }


def github_pr_payload(action='opened', sha='pr_head_sha', number=42):
    return {
        'action': action,
        'number': number,
        'pull_request': {'head': {'sha': sha}},
        'repository': {'clone_url': 'https://github.com/team/repo.git'},
    }


class GiteaWebhookTest(TestCase):
    """Gitea webhook：与GitHub同源（X-Gitea-Event + X-Hub-Signature-256 HMAC）"""

    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_user(
            username='gitea-admin', password='x123456', email='g@b.c', role='admin')
        self.task = AutomationTask.objects.create(
            name='Gitea冒烟', script_source='git', script_path='tests/',
            git_repo='https://gitea.local/team/repo.git', git_branch='main',
            created_by=self.admin)
        self.config = WebhookConfig.objects.create(
            name='Gitea仓', repo_url='https://gitea.local/team/repo.git',
            platform='gitea', secret=SECRET, branch_filter='main')
        self.config.tasks.add(self.task)

    def _post_gitea(self, payload, event='push', sign=True):
        body = json.dumps(payload).encode()
        headers = {'X-Gitea-Event': event}
        if sign:
            headers['X-Hub-Signature-256'] = 'sha256=' + hmac.new(
                SECRET.encode(), body, hashlib.sha256).hexdigest()
        return self.client.post('/api/automation/webhooks/git/',
                                data=body, content_type='application/json',
                                **{f'HTTP_{k.upper().replace("-", "_")}': v for k, v in headers.items()})

    def test_gitea_push_triggers(self):
        payload = {
            'ref': 'refs/heads/main', 'after': 'gitea-sha-1',
            'repository': {'clone_url': 'https://gitea.local/team/repo.git'},
        }
        resp = self._post_gitea(payload)
        assert resp.status_code == 200
        assert resp.json()['status'] == 'accepted'
        execution = ExecutionHistory.objects.filter(task=self.task).order_by('-id').first()
        assert execution.trigger_source == 'webhook'
        assert execution.commit_sha == 'gitea-sha-1'

    def test_gitea_invalid_signature(self):
        # 带repository使repo匹配成功，走到签名验证段
        payload = {'ref': 'refs/heads/main', 'after': 'x',
                   'repository': {'clone_url': 'https://gitea.local/team/repo.git'}}
        resp = self._post_gitea(payload, sign=False)
        assert resp.status_code == 401

    def test_gitea_pr_triggers(self):
        payload = {
            'action': 'opened', 'number': 7,
            'pull_request': {'head': {'sha': 'pr-head-sha'}},
            'repository': {'clone_url': 'https://gitea.local/team/repo.git',
                           'default_branch': 'main'},
        }
        resp = self._post_gitea(payload, event='pull_request')
        assert resp.status_code == 200
        execution = ExecutionHistory.objects.filter(task=self.task).order_by('-id').first()
        assert execution.pr_number == 7
        assert execution.commit_sha == 'pr-head-sha'


class SignatureTest(TestCase):
    """签名验证单元测试"""

    def test_github_valid_signature(self):
        body = b'{"test": 1}'
        sig = 'sha256=' + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
        assert _verify_github_signature(SECRET, body, sig) is True

    def test_github_wrong_secret(self):
        body = b'{"test": 1}'
        sig = 'sha256=' + hmac.new(b'other-secret', body, hashlib.sha256).hexdigest()
        assert _verify_github_signature(SECRET, body, sig) is False

    def test_github_missing_header(self):
        assert _verify_github_signature(SECRET, b'{}', '') is False

    def test_normalize_repo_url(self):
        # 协议、尾斜杠、大小写归一
        assert _normalize_repo_url('https://github.com/team/repo.git') == \
               _normalize_repo_url('github.com/team/repo.git')


class EventParseTest(TestCase):
    """事件解析测试"""

    def test_github_push(self):
        payload = github_push_payload(branch='dev', sha='sha1')
        result = _parse_github_event(payload, {'X-GitHub-Event': 'push'})
        assert result[0] == 'push'
        assert result[1] == 'dev'
        assert result[2] == 'sha1'
        assert result[4] == 'https://github.com/team/repo.git'

    def test_github_pr_opened(self):
        result = _parse_github_event(github_pr_payload('opened'),
                                     {'X-GitHub-Event': 'pull_request'})
        assert result[0] == 'pull_request'
        assert result[2] == 'pr_head_sha'
        assert result[3] == 42

    def test_github_pr_closed_ignored(self):
        # PR关闭不触发
        assert _parse_github_event(github_pr_payload('closed'),
                                   {'X-GitHub-Event': 'pull_request'}) is None

    def test_gitlab_push(self):
        payload = {
            'object_kind': 'push', 'ref': 'refs/heads/main', 'after': 'sha9',
            'repository': {'url': 'https://gitlab.com/team/repo.git'},
        }
        result = _parse_gitlab_event(payload, {})
        assert result[0] == 'push'
        assert result[1] == 'main'


class WebhookEndpointTest(TestCase):
    """端到端：webhook请求 → 投递记录 → celery触发（eager模式同步执行）"""

    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_user(
            username='ci-admin', password='x123456', email='a@b.c', role='admin')
        self.env = Environment.objects.create(
            name='ci-env', environment_type='test',
            executor_ip='1.2.3.4', executor_port=22, executor_username='root',
            docker_image='python:3.11', created_by=self.admin)
        self.task = AutomationTask.objects.create(
            name='CI冒烟', script_source='git', script_path='tests/',
            git_repo='https://github.com/team/repo.git', git_branch='main',
            environment=self.env, created_by=self.admin)
        self.config = WebhookConfig.objects.create(
            name='团队仓库', repo_url='https://github.com/team/repo.git',
            platform='github', secret=SECRET, branch_filter='main,dev')
        self.config.tasks.add(self.task)

    def _post_github(self, payload, event='push', sign=True, secret=SECRET):
        body = json.dumps(payload).encode()
        headers = {'X-GitHub-Event': event}
        if sign:
            headers['X-Hub-Signature-256'] = 'sha256=' + hmac.new(
                secret.encode(), body, hashlib.sha256).hexdigest()
        return self.client.post('/api/automation/webhooks/git/',
                                data=body, content_type='application/json',
                                **{f'HTTP_{k.upper().replace("-", "_")}': v for k, v in headers.items()})

    def test_push_triggers_task(self):
        resp = self._post_github(github_push_payload(sha='ci-sha-1'))
        assert resp.status_code == 200
        data = resp.json()
        assert data['status'] == 'accepted'

        delivery = WebhookDelivery.objects.get(id=data['delivery'])
        assert delivery.status == 'accepted'
        assert delivery.commit_sha == 'ci-sha-1'
        assert delivery.branch == 'main'

        # 执行历史带CI上下文（eager模式同步完成）
        execution = ExecutionHistory.objects.filter(task=self.task).order_by('-id').first()
        assert execution is not None
        assert execution.trigger_source == 'webhook'
        assert execution.commit_sha == 'ci-sha-1'
        assert execution.repo_url == 'https://github.com/team/repo.git'

    def test_invalid_signature_rejected(self):
        resp = self._post_github(github_push_payload(), sign=False)
        assert resp.status_code == 401
        delivery = WebhookDelivery.objects.filter(status='rejected').exists()
        assert delivery

    def test_branch_not_matching_ignored(self):
        resp = self._post_github(github_push_payload(branch='feature-x'))
        assert resp.status_code == 200
        assert resp.json()['status'] == 'ignored'
        assert not ExecutionHistory.objects.filter(
            task=self.task, trigger_source='webhook').exists()

    def test_pr_event_triggers(self):
        resp = self._post_github(github_pr_payload(), event='pull_request')
        assert resp.status_code == 200
        assert resp.json()['status'] == 'accepted'
        execution = ExecutionHistory.objects.filter(task=self.task).order_by('-id').first()
        assert execution.pr_number == 42
        assert execution.commit_sha == 'pr_head_sha'

    def test_unknown_repo_ignored(self):
        payload = github_push_payload()
        payload['repository']['clone_url'] = 'https://github.com/other/repo.git'
        resp = self._post_github(payload)
        assert resp.status_code == 200
        assert resp.json()['status'] == 'ignored'

    def test_push_disabled_ignored(self):
        self.config.on_push = False
        self.config.save()
        resp = self._post_github(github_push_payload())
        assert resp.json()['status'] == 'ignored'
