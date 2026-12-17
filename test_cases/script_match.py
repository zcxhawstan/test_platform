"""
用例脚本自动匹配服务

约定（编号即脚本名）：
- 平台用例编号 = pytest脚本文件名本身，如 test_lane_001.py
- automation_script 记录脚本在用例仓库内的相对路径（含目录）

匹配逻辑：
1. 在执行机的用例仓库目录中按编号（=文件名）查找（find）
2. 找到唯一 → 回写用例的 automation_script（仓库相对路径）
3. 找到多个 → 返回候选让用户选（暂取第一个并标记歧义）
4. 找不到 → 报告缺失，用例仍可手动填
"""
import logging
import shlex

logger = logging.getLogger(__name__)


class ScriptMatchService:
    """在执行机仓库目录中按用例编号查找脚本"""

    @staticmethod
    def find_script_by_case_number(ssh_service, repo_root, case_number):
        """单个用例编号 → (相对路径|None, 候选列表)

        repo_root: 执行机上的仓库绝对路径
        """
        from test_cases.models import TestCase
        script_name = TestCase.case_number_to_script_name(case_number)
        TestCase.validate_case_number(script_name)
        # find输出过滤：basename精确等于script_name（避免长名后缀误配）
        find_cmd = (
            f"find {shlex.quote(repo_root)} -type f -name '{script_name}' "
            f"! -path '*/.git/*' ! -path '*/__pycache__/*' 2>/dev/null"
        )
        success, stdout, stderr = ssh_service.execute_command(find_cmd)
        if not success:
            return None, [], stderr

        candidates = [l.strip() for l in stdout.split('\n')
                      if l.strip() and l.strip().rsplit('/', 1)[-1] == script_name]
        if not candidates:
            return None, [], None

        # 相对路径（去仓库根前缀）
        root = repo_root.rstrip('/')
        rel_candidates = []
        for path in candidates:
            if path.startswith(root + '/'):
                rel_candidates.append(path[len(root) + 1:])
            else:
                rel_candidates.append(path)  # 异常路径原样返回供上层判断

        # 唯一命中直接用；多个取第一个（返回全部候选供上层提示）
        return rel_candidates[0], rel_candidates, None

    @staticmethod
    def match_cases(ssh_service, repo_root, case_numbers):
        """批量匹配：返回 {matched: {case_number: rel_path}, missing: [case_number], ambiguous: {...}}"""
        matched, missing, ambiguous = {}, [], {}
        for cn in case_numbers:
            rel, cands, err = ScriptMatchService.find_script_by_case_number(
                ssh_service, repo_root, cn)
            if rel is None:
                missing.append(cn)
            elif len(cands) > 1:
                ambiguous[cn] = cands
                matched[cn] = rel
            else:
                matched[cn] = rel
        return {'matched': matched, 'missing': missing, 'ambiguous': ambiguous}

    @staticmethod
    def scan_repository_scripts(ssh_service, repo_root):
        """扫描仓库全部pytest脚本 → [(相对路径, 候选用例编号列表)]

        pytest自动发现的文件：test_*.py（编号即脚本名，恒等候选）
        """
        find_cmd = (
            f"find {shlex.quote(repo_root)} -type f -name 'test_*.py' "
            f"! -path '*/.git/*' ! -path '*/__pycache__/*' ! -name conftest.py 2>/dev/null"
        )
        success, stdout, stderr = ssh_service.execute_command(find_cmd)
        if not success:
            return [], stderr

        from test_cases.models import TestCase
        results = []
        for line in stdout.split('\n'):
            path = line.strip()
            if not path:
                continue
            rel = path[len(repo_root.rstrip('/')) + 1:] if path.startswith(repo_root) else path
            fname = rel.rsplit('/', 1)[-1]
            candidates = TestCase.script_to_case_number_candidates(fname)
            results.append((rel, candidates))
        return results, None
