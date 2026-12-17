"""
Test case views.
"""

import logging
import re
import shlex
from django.core.exceptions import ValidationError
from django.db.models import Q
from automation.serializers import GIT_REPO_VALIDATOR

from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter
from io import BytesIO

from utils.response import APIResponse
from utils.permissions import IsOwnerOrReadOnly, IsAdminUser
from .models import TestCase
from .serializers import TestCaseSerializer, TestCaseImportSerializer

logger = logging.getLogger(__name__)

# 导入模板列（与 demo/测试用例导入模板.xlsx 对齐）
IMPORT_COLUMNS = ['模块', '用例编号', '用例名称', '用例说明', '前置条件', '优先级', '测试步骤', '预期结果', '测试数据来源']

# 优先级归一：直接P0-P3，同时兼容历史中文写法（低/中/高/紧急）
PRIORITY_MAP = {'P0': 'P0', 'P1': 'P1', 'P2': 'P2', 'P3': 'P3',
                '低': 'P3', '中': 'P2', '高': 'P1', '紧急': 'P0',
                'p0': 'P0', 'p1': 'P1', 'p2': 'P2', 'p3': 'P3'}


def _cell_str(value):
    """Excel单元格转字符串（NaN/None/数字安全处理，pandas空单元格为float nan）"""
    if value is None:
        return ''
    if isinstance(value, float):
        if value != value:  # NaN（pandas空单元格）
            return ''
        if value.is_integer():
            return str(int(value))
    return str(value).strip()


class TestCaseViewSet(viewsets.ModelViewSet):
    queryset = TestCase.objects.all()
    serializer_class = TestCaseSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['module', 'priority', 'status', 'product', 'project', 'version']
    search_fields = ['title', 'description', 'module', 'case_number']
    ordering_fields = ['created_at', 'priority', 'title', 'case_number']
    ordering = ['-created_at']

    def get_permissions(self):
        if self.action in ['destroy']:
            return [IsAdminUser()]
        elif self.action in ['update', 'partial_update']:
            return [IsOwnerOrReadOnly()]
        return [IsAuthenticated()]

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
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

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return APIResponse.created(serializer.data, '用例创建成功')

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return APIResponse.success(serializer.data, '用例更新成功')

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        self.perform_destroy(instance)
        return APIResponse.success(message='用例删除成功')

    # ------------------------------------------------------------------
    # 模板下载
    # ------------------------------------------------------------------
    @action(detail=False, methods=['get'])
    def import_template(self, request):
        """下载导入模板（结构与示例对齐 demo/测试用例导入模板.xlsx）"""
        wb = Workbook()
        ws = wb.active
        ws.title = '测试用例'

        # 表头（加粗+底色，业内常见模板样式）
        header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
        ws.append(IMPORT_COLUMNS)
        for cell in ws[1]:
            cell.font = Font(bold=True, color='FFFFFF')
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal='center', vertical='center')

        # 示例行（帮助用户理解每列怎么填，导入时示例行可删）
        example = [
            'c2c_sys', 'test_demo_001.py', '示例：验证登录功能',
            '示例描述：验证正确账号密码可以成功登录系统',
            '1. 系统已部署\n2. 测试账号已创建',
            'P1',
            '1. 打开登录页\n2. 输入正确的账号密码\n3. 点击登录按钮',
            '1. 登录成功跳转首页\n2. 显示用户名',
            '测试账号: test_user\n浏览器: Chrome',
        ]
        ws.append(example)

        # 用例编号列提示：可留空自动分配
        note_row = len(IMPORT_COLUMNS) + 1
        for col, width in zip('ABCDEFGHI', [12, 20, 28, 30, 24, 10, 36, 28, 24]):
            ws.column_dimensions[col].width = width

        # 第二个sheet：填写说明
        ws2 = wb.create_sheet('填写说明')
        instructions = [
            ['列名', '是否必填', '说明'],
            ['模块', '必填', '用例所属模块，自动编号按模块分配序号'],
            ['用例编号', '选填',
             '统一规范 = pytest脚本文件名：test_ 开头、全小写字母/数字/下划线、以 .py 结尾，'
             '如 test_lane_001.py（编号即脚本名，平台按文件名在用例仓库定位脚本执行）。'
             '留空自动分配 test_<模块>_<序号>.py；填写则需全平台唯一'],
            ['用例名称', '必填', '用例名称'],
            ['用例说明', '选填', '用例背景与验证目的'],
            ['前置条件', '选填', '执行该用例前需要满足的条件'],
            ['优先级', '选填', 'P0/P1/P2/P3（P0最高），兼容中文低/中/高/紧急，默认"P2"'],
            ['测试步骤', '选填', '按行编号填写步骤，多行用换行（Alt+Enter）'],
            ['预期结果', '必填', '步骤执行后预期的结果'],
            ['测试数据来源', '选填', '测试数据、工具、环境资源说明'],
            ['', '', ''],
            ['说明', '', '1. 首行表头与示例行请保留结构；示例行（test_demo_001.py）可删除'],
            ['', '', '2. 创建人自动记录为当前登录用户，无需填写'],
            ['', '', '3. 用例编号重复或格式错误时，该行导入失败并提示行号，其余行正常导入'],
            ['', '', '4. 编号要与用例仓库中的pytest脚本文件名完全一致（一个用例一个脚本文件）'],
        ]
        for row in instructions:
            ws2.append(row)
        for cell in ws2[1]:
            cell.font = Font(bold=True)
        ws2.column_dimensions['A'].width = 16
        ws2.column_dimensions['B'].width = 10
        ws2.column_dimensions['C'].width = 66

        output = BytesIO()
        wb.save(output)
        output.seek(0)

        from django.http import HttpResponse
        response = HttpResponse(
            output.read(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        response['Content-Disposition'] = 'attachment; filename="test_case_import_template.xlsx"'
        return response

    # ------------------------------------------------------------------
    # Excel导入
    # ------------------------------------------------------------------
    @action(detail=False, methods=['post'])
    def import_excel(self, request):
        """导入测试用例

        - 列结构见 IMPORT_COLUMNS（模板一致）
        - 用例编号：留空自动分配；填写则校验格式与全平台唯一
        - 创建人：自动取当前登录用户
        - 校验失败的行跳过并在响应中列出行号与原因，其余行正常导入
        """
        import pandas as pd

        serializer = TestCaseImportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        file = serializer.validated_data['file']

        try:
            df = pd.read_excel(file, sheet_name=0)
        except Exception as e:
            return APIResponse.error(f'文件解析失败: {e}')

        # 列名校验（允许顺序不同，缺失列按空处理；错误列名提示）
        df.columns = [_cell_str(c) for c in df.columns]
        missing = [c for c in ['模块', '用例名称', '预期结果'] if c not in df.columns]
        if missing:
            return APIResponse.error(
                f'模板缺少必需列: {missing}，请从平台下载最新模板')

        created, errors = 0, []
        # 预载全平台已有编号（唯一性校验一次查全，避免逐行查库）
        existing_numbers = set(TestCase.objects.values_list('case_number', flat=True))

        for idx, row in df.iterrows():
            excel_row = idx + 2  # Excel实际行号（含表头）
            module = _cell_str(row.get('模块'))
            title = _cell_str(row.get('用例名称'))
            expected = _cell_str(row.get('预期结果'))
            case_number = _cell_str(row.get('用例编号'))

            if not title:
                continue  # 空行/示例占位行跳过
            if not module:
                errors.append({'row': excel_row, 'reason': '模块为空'})
                continue
            if not expected:
                errors.append({'row': excel_row, 'reason': '预期结果为空'})
                continue

            # 优先级映射（中文/P0-P3/枚举值均支持）
            priority_raw = _cell_str(row.get('优先级')) or 'P2'
            priority = PRIORITY_MAP.get(priority_raw, priority_raw)
            if priority not in dict(TestCase.PRIORITY_CHOICES):
                priority = 'P2'

            # 测试步骤：按行拆分为列表
            steps_text = _cell_str(row.get('测试步骤'))
            steps = [s.strip() for s in re.split(r'\n+', steps_text) if s.strip()]

            # 编号处理
            try:
                if case_number:
                    TestCase.validate_case_number(case_number)
                    if case_number in existing_numbers:
                        raise ValueError(f'用例编号已存在: {case_number}')
                case = TestCase.create_with_number(
                    case_number=case_number or None,
                    title=title,
                    description=_cell_str(row.get('用例说明')) or None,
                    module=module,
                    priority=priority,
                    status='draft',
                    preconditions=_cell_str(row.get('前置条件')) or None,
                    steps=steps,
                    expected_result=expected,
                    created_by=request.user,  # 创建人自动取登录用户
                )
                existing_numbers.add(case.case_number)
                created += 1
            except ValueError as e:
                errors.append({'row': excel_row, 'reason': str(e)})
            except Exception as e:
                errors.append({'row': excel_row, 'reason': f'创建失败: {e}'})

        result = {'count': created, 'errors': errors}
        if created and not errors:
            return APIResponse.success(result, f'成功导入{created}条用例')
        if created and errors:
            return APIResponse.success(result, f'导入{created}条，{len(errors)}条失败（详见errors）')
        return APIResponse.error('导入失败：无成功用例', data={'count': 0, 'errors': errors})

    # ------------------------------------------------------------------
    # Excel导出
    # ------------------------------------------------------------------
    @action(detail=False, methods=['get'])
    def export_excel(self, request):
        queryset = self.filter_queryset(self.get_queryset())

        wb = Workbook()
        ws = wb.active
        ws.title = '测试用例'

        # 与导入模板同构：导出的文件可直接再次导入
        headers = IMPORT_COLUMNS + ['状态', '创建人', '创建时间']
        ws.append(headers)
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.alignment = Alignment(horizontal='center')

        priority_display = dict(TestCase.PRIORITY_CHOICES)
        # 优先级枚举值 → 中文（导出后可直接回导）
        priority_display = {v: k for k, v in priority_display.items()}
        status_display = dict(TestCase.STATUS_CHOICES)
        status_display = {v: k for k, v in status_display.items()}

        for case in queryset:
            # steps兼容两种历史格式：字符串列表（新）/ dict列表（旧）
            steps = case.steps or []
            if steps and isinstance(steps[0], dict):
                steps = [s.get('step', '') or str(s) for s in steps]
            ws.append([
                case.module,
                case.case_number,
                case.title,
                case.description or '',
                case.preconditions or '',
                priority_display.get(case.priority, case.priority),
                '\n'.join(steps),
                case.expected_result,
                case.description or '',  # 测试数据来源（模型无独立字段，占位描述）
                status_display.get(case.status, case.status),
                case.created_by.username,
                case.created_at.strftime('%Y-%m-%d %H:%M:%S')
            ])

        output = BytesIO()
        wb.save(output)
        output.seek(0)

        from django.http import HttpResponse
        response = HttpResponse(
            output.read(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        response['Content-Disposition'] = 'attachment; filename="test_cases.xlsx"'
        return response

    @action(detail=False, methods=['get'])
    def statistics(self, request):
        from .services import TestCaseService
        stats = TestCaseService.get_statistics()
        return APIResponse.success(stats, '统计数据获取成功')

    # ------------------------------------------------------------------
    # 用例-脚本自动匹配（pytest命名规范约定）
    # ------------------------------------------------------------------
    @action(detail=False, methods=['post'])
    def match_scripts(self, request):
        """按编号在执行机用例仓库中批量匹配脚本并回写用例

        约定：编号即pytest脚本文件名（test_lane_001.py），按文件名在仓库任意子目录定位
        入参：environment_id（执行机环境）、git_repo（仓库地址，用于定位已克隆目录）
        可选：case_ids（不传则匹配全部无automation_script的用例）

        返回：matched（成功回写）/ already（已有路径跳过）/ missing（仓库无此脚本）
        / ambiguous（多候选取第一个）+ 每类的用例编号明细
        """
        from automation.models import Environment
        from automation.services import SSHService
        from .script_match import ScriptMatchService

        environment_id = request.data.get('environment_id')
        git_repo = request.data.get('git_repo', '')
        case_ids = request.data.get('case_ids', [])
        overwrite = bool(request.data.get('overwrite', False))

        if not environment_id:
            return APIResponse.error('请提供 environment_id（执行机环境）')
        try:
            environment = Environment.objects.get(id=environment_id)
        except Environment.DoesNotExist:
            return APIResponse.error('执行机环境不存在')

        if not (environment.executor_ip and environment.executor_username):
            return APIResponse.error('该环境未配置执行机SSH信息，无法匹配脚本')

        # 无git_repo时按"该环境全部任务中出现过的仓库"也不合理——必须明确
        if not git_repo:
            return APIResponse.error('请提供 git_repo（用例仓库地址，用于在执行机定位仓库目录）')

        try:
            GIT_REPO_VALIDATOR(git_repo)
        except (ValidationError, TypeError):
            return APIResponse.error('仓库地址格式不合法')

        # 同步失败立即返回，避免把旧仓库内容当作本次匹配结果。
        ssh = SSHService(environment=environment, execution=None)
        try:
            if not ssh.connect():
                return APIResponse.error('无法连接执行机，请检查SSH配置')

            repo_name = git_repo.rstrip('/').split('/')[-1].replace('.git', '')
            repo_root = f'/opt/automation/repos/{repo_name}'
            # 确保仓库存在（不存在则克隆，存在则pull）
            ls_ok, _, _ = ssh.execute_command(f'ls -d {shlex.quote(repo_root + "/.git")}')
            if not ls_ok:
                command = f'git clone -- {shlex.quote(git_repo)} {shlex.quote(repo_root)}'
            else:
                command = f'cd {shlex.quote(repo_root)} && git pull --ff-only'
            synced, _, _ = ssh.execute_command(command)
            if not synced:
                return APIResponse.error('仓库同步失败，请检查仓库地址与执行机权限')

            # 待匹配用例集
            qs = TestCase.objects.all()
            if case_ids:
                qs = qs.filter(id__in=case_ids)
            elif not overwrite:
                qs = qs.filter(Q(automation_script__isnull=True) | Q(automation_script=''))
            case_numbers = list(qs.values_list('case_number', flat=True))
            if not case_numbers:
                return APIResponse.success({'matched': {}, 'missing': [], 'ambiguous': {}},
                                          '没有待匹配的用例')

            result = ScriptMatchService.match_cases(ssh, repo_root, case_numbers)

            # 回写
            updated = 0
            for cn, rel in result['matched'].items():
                TestCase.objects.filter(case_number=cn).update(automation_script=rel)
                updated += 1

            msg = (f'匹配成功{len(result["matched"])}条'
                   + (f'，未找到{len(result["missing"])}条' if result['missing'] else '')
                   + (f'，多候选取第一个{len(result["ambiguous"])}条' if result['ambiguous'] else ''))
            return APIResponse.success({
                'matched': result['matched'],
                'missing': result['missing'],
                'ambiguous': result['ambiguous'],
                'scanned_root': repo_root,
            }, msg)
        finally:
            ssh.close()

    @action(detail=True, methods=['get'])
    def script_candidates(self, request, pk=None):
        """查看单个用例在仓库中的候选脚本（多候选时人工确认）"""
        from automation.models import Environment
        from automation.services import SSHService
        from .script_match import ScriptMatchService

        environment_id = request.query_params.get('environment_id')
        git_repo = request.query_params.get('git_repo', '')
        if not environment_id or not git_repo:
            return APIResponse.error('需要 environment_id 与 git_repo 参数')
        try:
            GIT_REPO_VALIDATOR(git_repo)
        except (ValidationError, TypeError):
            return APIResponse.error('仓库地址格式不合法')
        try:
            environment = Environment.objects.get(id=environment_id)
        except Environment.DoesNotExist:
            return APIResponse.error('环境不存在')

        case = self.get_object()
        repo_name = git_repo.rstrip('/').split('/')[-1].replace('.git', '')
        repo_root = f'/opt/automation/repos/{repo_name}'

        ssh = SSHService(environment=environment, execution=None)
        try:
            if not ssh.connect():
                return APIResponse.error('无法连接执行机')
            _, cands, err = ScriptMatchService.find_script_by_case_number(
                ssh, repo_root, case.case_number)
            return APIResponse.success({'candidates': cands or [], 'error': err})
        finally:
            ssh.close()
