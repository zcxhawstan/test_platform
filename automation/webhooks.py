"""Git webhook 接收：代码事件自动触发冒烟任务

无认证入口（仓库平台无法携带用户token），安全完全依赖签名验证：
- GitHub: X-Hub-Signature-256 (HMAC-SHA256)
- GitLab: X-Gitlab-Token（明文比对）
- Gitee:  X-Gitee-Token（明文比对）

接口必须立即返回（仓库平台超时约10秒），事件解析与任务触发交给celery。
"""
import hashlib
import hmac
import json
import logging

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework import status

from .models import WebhookConfig, WebhookDelivery
from .tasks import trigger_from_webhook

logger = logging.getLogger(__name__)


def _verify_github_signature(secret, payload_body, signature_header):
    """验证 GitHub X-Hub-Signature-256: sha256=<hexdigest>"""
    if not signature_header or not signature_header.startswith('sha256='):
        return False
    expected = hmac.new(secret.encode(), payload_body, hashlib.sha256).hexdigest()
    received = signature_header.split('=', 1)[1]
    return hmac.compare_digest(expected, received)


def _verify_gitee_signature(secret, token_header):
    """Gitee X-Gitee-Token 明文比对"""
    return bool(token_header) and hmac.compare_digest(secret, token_header)


def _normalize_repo_url(url):
    """统一仓库URL格式便于匹配（去协议、去尾斜杠、统一小写host）"""
    if not url:
        return ''
    url = url.strip().rstrip('/')
    if '://' in url:
        url = url.split('://', 1)[1]
    return url


def _parse_github_event(payload, headers):
    """解析GitHub push/pull_request事件，返回 (event, branch, sha, pr_number, repo_url) 或 None"""
    event = headers.get('X-GitHub-Event', '')
    if event == 'push':
        ref = payload.get('ref', '')  # refs/heads/main
        branch = ref.replace('refs/heads/', '') if ref.startswith('refs/heads/') else ref
        return ('push', branch, payload.get('after'), None,
                payload.get('repository', {}).get('clone_url') or payload.get('repository', {}).get('html_url'))
    if event == 'pull_request':
        action = payload.get('action')
        if action not in ('opened', 'synchronize', 'reopened'):
            return None
        pr = payload.get('pull_request', {})
        return ('pull_request', payload.get('repository', {}).get('default_branch', 'main'),
                pr.get('head', {}).get('sha'), payload.get('number'),
                payload.get('repository', {}).get('clone_url') or payload.get('repository', {}).get('html_url'))
    return None


def _parse_gitlab_event(payload, headers):
    """解析GitLab push/MR事件"""
    if 'object_kind' not in payload:
        return None
    kind = payload.get('object_kind')
    if kind == 'push':
        ref = payload.get('ref', '')
        branch = ref.replace('refs/heads/', '')
        return ('push', branch, payload.get('after'), None, payload.get('repository', {}).get('url'))
    if kind == 'merge_request':
        action = payload.get('object_attributes', {}).get('action')
        if action not in ('open', 'update', 'reopen'):
            return None
        attrs = payload.get('object_attributes', {})
        return ('pull_request', attrs.get('target_branch'), attrs.get('last_commit', {}).get('id'),
                attrs.get('iid'), payload.get('repository', {}).get('url'))
    return None


def _parse_gitea_event(payload, headers):
    """解析Gitea push/PR事件

    Gitea的webhook格式与GitHub高度相似（同源），差异：
    - 事件头为 X-Gitea-Event（取值 push / pull_request）
    - 签名头与GitHub相同（X-Hub-Signature-256，HMAC-SHA256）
    - repository字段为 clone_url/html_url，PR事件结构基本一致
    """
    event = headers.get('X-Gitea-Event', '')
    if event == 'push':
        ref = payload.get('ref', '')
        branch = ref.replace('refs/heads/', '') if ref.startswith('refs/heads/') else ref
        # Gitea push带 commits 数组与 after 字段（与GitHub一致）
        sha = payload.get('after') or (payload.get('commits') or [{}])[-1].get('id')
        return ('push', branch, sha, None,
                payload.get('repository', {}).get('clone_url')
                or payload.get('repository', {}).get('html_url'))
    if event == 'pull_request':
        action = payload.get('action')
        if action not in ('opened', 'synchronize', 'reopened'):
            return None
        pr = payload.get('pull_request', {})
        return ('pull_request', payload.get('repository', {}).get('default_branch', 'main'),
                pr.get('head', {}).get('sha'), payload.get('number'),
                payload.get('repository', {}).get('clone_url')
                or payload.get('repository', {}).get('html_url'))
    return None


def _parse_gitee_event(payload, headers):
    """解析Gitee push/PR事件"""
    if 'hook_name' in payload or 'push' in payload:
        commits = payload.get('commits', [])
        if commits:
            branch = payload.get('ref', '').replace('refs/heads/', '')
            return ('push', branch, commits[-1].get('id'), None,
                    payload.get('repository', {}).get('url') or payload.get('repository', {}).get('html_url'))
    if 'pull_request' in payload:
        action = payload.get('action')
        if action not in ('open', 'update', 'reopen'):
            return None
        pr = payload.get('pull_request', {})
        return ('pull_request', payload.get('base'), pr.get('head', {}).get('sha'),
                pr.get('number'), payload.get('repository', {}).get('url'))
    return None


@csrf_exempt
@require_POST
@api_view(['POST'])
@permission_classes([AllowAny])  # 无认证入口，安全靠HMAC签名验证
def git_webhook(request):
    """接收Git仓库webhook，验证签名后异步触发匹配的任务"""
    payload_body = request.body

    # 平台识别（headers 大小写不敏感由 django 处理）
    platform = None
    if 'X-Gitea-Event' in request.headers:
        platform = 'gitea'
    elif 'X-Hub-Signature-256' in request.headers or 'X-GitHub-Event' in request.headers:
        platform = 'github'
    elif 'X-Gitlab-Token' in request.headers or 'X-Gitlab-Event' in request.headers:
        platform = 'gitlab'
    elif 'X-Gitee-Token' in request.headers or 'X-Gitee-Event' in request.headers:
        platform = 'gitee'

    if not platform:
        return JsonResponse({'detail': '无法识别webhook来源平台'},
                            status=status.HTTP_400_BAD_REQUEST)

    try:
        payload = json.loads(payload_body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'detail': '无效的JSON payload'},
                            status=status.HTTP_400_BAD_REQUEST)

    # 事件解析（先解析后匹配，未命中规则也记录投递）
    parser = {'github': _parse_github_event,
              'gitlab': _parse_gitlab_event,
              'gitea': _parse_gitea_event,
              'gitee': _parse_gitee_event}[platform]
    parsed = parser(payload, request.headers)
    if not parsed:
        # 非关注事件（如 star/watch），静默接受
        return JsonResponse({'status': 'ignored', 'reason': 'event not watched'})

    event, branch, commit_sha, pr_number, repo_url = parsed
    normalized_repo = _normalize_repo_url(repo_url)

    # 匹配WebhookConfig（repo_url 或可推导的克隆地址）
    configs = [c for c in WebhookConfig.objects.filter(enabled=True, platform=platform)
               if _normalize_repo_url(c.repo_url) == normalized_repo]
    if not configs:
        return JsonResponse({'status': 'ignored', 'reason': 'repo not configured'})

    config = configs[0]

    # 签名验证（每个仓库独立secret）
    if platform in ('github', 'gitea'):
        # Gitea与GitHub同源：均用 X-Hub-Signature-256（HMAC-SHA256）
        valid = _verify_github_signature(config.secret, payload_body,
                                          request.headers.get('X-Hub-Signature-256', ''))
    elif platform == 'gitlab':
        valid = hmac.compare_digest(config.secret,
                                    request.headers.get('X-Gitlab-Token', ''))
    else:
        valid = _verify_gitee_signature(config.secret,
                                        request.headers.get('X-Gitee-Token', ''))

    if not valid:
        WebhookDelivery.objects.create(
            config=config, event=event, status='rejected',
            commit_sha=commit_sha, branch=branch, pr_number=pr_number,
            detail='签名验证失败')
        logger.warning('webhook签名验证失败: repo=%s event=%s', config.repo_url, event)
        return JsonResponse({'detail': '签名验证失败'}, status=status.HTTP_401_UNAUTHORIZED)

    # 事件类型开关
    if event == 'push' and not config.on_push:
        reason = 'push触发未启用'
    elif event == 'pull_request' and not config.on_pull_request:
        reason = 'PR触发未启用'
    elif not config.match_branch(branch):
        reason = f'分支 {branch} 不匹配过滤规则'
    else:
        reason = None

    if reason:
        WebhookDelivery.objects.create(
            config=config, event=event, status='ignored',
            commit_sha=commit_sha, branch=branch, pr_number=pr_number, detail=reason)
        return JsonResponse({'status': 'ignored', 'reason': reason})

    # 触发：交给celery异步执行（本接口必须快速返回）
    delivery = WebhookDelivery.objects.create(
        config=config, event=event, status='accepted',
        commit_sha=commit_sha, branch=branch, pr_number=pr_number,
        payload={
            'pusher': payload.get('pusher', {}).get('name') if isinstance(payload.get('pusher'), dict) else None,
            'sender': (payload.get('sender') or {}).get('login'),
        })

    trigger_from_webhook.delay(delivery.id)

    return JsonResponse({'status': 'accepted', 'delivery': delivery.id,
                         'event': event, 'branch': branch})
