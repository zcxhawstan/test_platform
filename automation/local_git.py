"""本地Git服务：无执行机场景下的代码拉取（本地路径/本地可达仓库）

CI 场景的本地冒烟：平台进程直接 git clone/fetch/checkout 到本地工作目录，
不依赖远程执行机。与 services.GitService（SSH远程）互补。
"""
import logging
import os
import shlex
import subprocess

logger = logging.getLogger(__name__)

# 本地git工作目录（相对项目根）
LOCAL_REPOS_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                'local_repos')


class LocalGitService:
    """本地git操作：clone/fetch + 分支或commit精确checkout"""

    @staticmethod
    def get_repo_path(task):
        """本地仓库路径：{LOCAL_REPOS_ROOT}/{仓库名}"""
        repo_name = task.git_repo.rstrip('/').split('/')[-1].replace('.git', '') or 'repo'
        return os.path.join(LOCAL_REPOS_ROOT, repo_name)

    @classmethod
    def clone_or_pull_local(cls, task, commit_sha=None):
        """拉取代码到本地，返回 (success, repo_path|错误信息)

        commit_sha：CI触发时精确checkout（fetch后checkout该提交）
        """
        repo_path = cls.get_repo_path(task)
        os.makedirs(LOCAL_REPOS_ROOT, exist_ok=True)

        def _run(cmd, cwd=None):
            # 列表参数直跑（不经shell），仓库地址/分支/commit均已白名单校验
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=300, cwd=cwd)
            return p.returncode == 0, p.stdout, p.stderr

        if not os.path.isdir(os.path.join(repo_path, '.git')):
            ok, _, err = _run(['git', 'clone', task.git_repo, repo_path])
            if not ok:
                return False, f'克隆仓库失败: {err.strip()[:300]}'
        elif commit_sha:
            ok, _, err = _run(['git', 'fetch', 'origin'], cwd=repo_path)
            if not ok:
                return False, f'fetch远端更新失败: {err.strip()[:300]}'
        else:
            ok, _, err = _run(['git', 'pull', 'origin', task.git_branch], cwd=repo_path)
            if not ok:
                return False, f'拉取代码失败: {err.strip()[:300]}'

        if commit_sha:
            ok, _, err = _run(['git', 'checkout', commit_sha], cwd=repo_path)
            if not ok:
                return False, f'checkout提交 {commit_sha} 失败: {err.strip()[:300]}'
        else:
            ok, _, err = _run(['git', 'checkout', task.git_branch], cwd=repo_path)
            if not ok:
                return False, f'切换分支失败: {err.strip()[:300]}'

        logger.info('本地Git拉取成功: repo=%s commit=%s path=%s',
                    task.git_repo, commit_sha or task.git_branch, repo_path)
        return True, repo_path
