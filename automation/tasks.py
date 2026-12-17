from celery import shared_task
import logging
import subprocess
import os
import shlex
import sys
import time
import json
import signal
import threading
from datetime import datetime, timedelta
from django.conf import settings
from django.utils import timezone
from .models import AutomationTask, ExecutionHistory, Log, Report
from .services import execute_task_on_remote
from django.contrib.auth import get_user_model
from django.db import transaction

User = get_user_model()

logger = logging.getLogger(__name__)

import traceback

# 全局字典，用于存储正在执行的任务进程（仅本进程内的本地进程管理，非互斥用途；
# 以 execution.id 为键——同一任务的不同次执行是不同进程）
task_processes = {}

from .task_lock import (acquire_task_lock, release_task_lock, refresh_task_lock,
                        set_stop_flag, clear_stop_flag, should_stop,
                        TaskLockUnavailable)  # noqa: E402,F401  统一从task_lock导出（Redis原子token锁+跨进程停止标志）

def log_with_context(execution, level, message, exception=None, context=None):
    """记录带上下文信息的日志"""
    log_data = {
        'message': message,
        'timestamp': datetime.now().isoformat(),
        'level': level,
    }
    
    if exception:
        log_data['exception'] = {
            'type': type(exception).__name__,
            'message': str(exception),
            'traceback': traceback.format_exc()
        }
    
    if context:
        log_data['context'] = context
    
    # 将日志数据转换为JSON格式，便于解析
    log_message = json.dumps(log_data, ensure_ascii=False, indent=2)
    
    # 创建日志记录
    Log.objects.create(
        execution=execution,
        level=level,
        message=log_message
    )
    
    # 同时输出到日志（便于worker侧排查）
    getattr(logger, level.lower(), logger.info)(message)
    if exception:
        logger.error('异常: %s: %s', type(exception).__name__, exception)

def log_error_with_stack(execution, message, exception, context=None):
    """记录错误信息（包含堆栈跟踪）"""
    log_with_context(execution, 'ERROR', message, exception, context)

def log_info_with_context(execution, message, context=None):
    """记录信息日志（带上下文）"""
    log_with_context(execution, 'INFO', message, context=context)

def log_warning_with_context(execution, message, context=None):
    """记录警告日志（带上下文）"""
    log_with_context(execution, 'WARNING', message, context=context)

def kill_process_tree(pid):
    """终止进程树"""
    try:
        import psutil
        parent = psutil.Process(pid)
        children = parent.children(recursive=True)
        for child in children:
            child.terminate()
        parent.terminate()
        gone, alive = psutil.wait_procs(children + [parent], timeout=3)
        for p in alive:
            p.kill()
    except Exception as e:
        logger.error('终止进程失败: %s', e)


def _parse_local_junit(junit_path):
    """解析本地junitxml，返回用例统计dict（文件不存在/解析失败返回None）"""
    import xml.etree.ElementTree as ET
    if not os.path.isfile(junit_path):
        return None
    try:
        root = ET.parse(junit_path).getroot()
        suites = root.findall('.//testsuite')
        if not suites:
            return None
        summary = {
            'total': sum(int(s.get('tests', 0)) for s in suites),
            'failed': sum(int(s.get('failures', 0)) for s in suites),
            'errors': sum(int(s.get('errors', 0)) for s in suites),
            'skipped': sum(int(s.get('skipped', 0)) for s in suites),
            'time': round(sum(float(s.get('time', 0)) for s in suites), 3),
        }
        summary['passed'] = summary['total'] - summary['failed'] - summary['errors'] - summary['skipped']
        return summary
    except (ET.ParseError, ValueError) as e:
        logger.warning('junitxml解析失败 %s: %s', junit_path, e)
        return None

def _fail_pending_execution(execution, reason):
    """把复用型的pending执行记录置为failed，让计划侧能读到本次触发的明确结果"""
    ExecutionHistory.objects.filter(id=execution.id, status='pending').update(
        status='failed', end_time=timezone.now())
    try:
        log_with_context(
            ExecutionHistory.objects.get(id=execution.id),
            'ERROR', f'本次触发未执行: {reason}')
    except Exception:
        logger.warning('写失败日志失败 execution=%s: %s', execution.id, reason)


def _start_lock_watchdog(task_id, execution_id, lock_token, lock_ttl, process=None):
    """锁续期+停止检查看门狗线程

    - 周期性用token原子续期任务锁，长任务不因TTL到期被其他worker抢占
    - 续期失败（锁已失去所有权）记日志并停止续期，不阻塞执行主流程
    - 发现Redis停止标志时终止本地进程（stop请求可能在另一个worker进程）
    返回线程对象（daemon=True，主流程结束即退出）。
    """
    import threading as _threading

    interval = 1
    stop_event = _threading.Event()

    def _watch():
        while not stop_event.wait(interval):
            if not refresh_task_lock(task_id, lock_token, ttl_seconds=lock_ttl):
                logger.warning('任务锁续期失败（已失去所有权或Redis异常）task=%s', task_id)
                if process is not None and process.poll() is None:
                    kill_process_tree(process.pid)
                return
            if process is not None and should_stop(task_id):
                logger.warning('检测到停止标志，终止本地进程 execution=%s', execution_id)
                kill_process_tree(process.pid)
                return

    thread = _threading.Thread(target=_watch, daemon=True,
                               name=f'lock-watchdog-{task_id}')
    thread.stop_event = stop_event
    thread.start()
    return thread


def _stop_lock_watchdog(thread):
    """通知看门狗线程退出"""
    if thread is not None:
        thread.stop_event.set()


@shared_task(bind=True, max_retries=0)
def execute_automation_task(self, task_id, user_id, trigger_context=None, execution_id=None):
    """执行自动化测试任务（带超时控制和执行锁）

    trigger_context: CI触发上下文 {commit_sha, pr_number, repo_url, branch, trigger_source}
    execution_id: 调用方（如测试计划）预创建的执行记录ID；命中且状态为pending时复用，
                  保证计划与本次执行一一绑定。缺省时按旧逻辑自建执行记录（兼容现有调用）。
    """
    execution = None
    task = None
    lock_token = None
    lock_ttl = None
    watchdog = None
    trigger_context = trigger_context or {}

    # 0. 复用调用方预创建的执行记录（计划执行：先有记录再派发，避免拿旧结果串写）
    if execution_id:
        try:
            execution = ExecutionHistory.objects.get(id=execution_id)
            if execution.task_id != task_id or execution.status != 'pending':
                return {'status': 'failed', 'message': '执行记录不属于本任务或已被处理'}
        except ExecutionHistory.DoesNotExist:
            return {'status': 'failed', 'message': '执行记录不存在'}

    try:
        # 1. 获取任务分布式锁（token所有权锁：仅持有者可释放/续期）
        task = AutomationTask.objects.get(id=task_id)
        lock_ttl = (task.timeout or 1800) + 600
        try:
            lock_token = acquire_task_lock(task_id, ttl_seconds=lock_ttl)
        except TaskLockUnavailable as e:
            if execution is not None:
                _fail_pending_execution(execution, f'任务锁服务不可用，拒绝执行: {e}')
            return {'status': 'failed', 'message': f'任务锁服务不可用，拒绝执行: {e}'}
        if not lock_token:
            if execution is not None:
                _fail_pending_execution(execution, '任务正在执行中，本次触发未执行')
            return {'status': 'failed', 'message': '任务正在执行中，请等待上一次执行完成'}

        user = User.objects.get(id=user_id)

        # 2. CAS原子抢占状态：仅当任务不在running时置为running，防止并发执行
        claimed = AutomationTask.objects.filter(
            id=task_id
        ).exclude(
            status='running'
        ).update(status='running', updated_at=timezone.now())
        if not claimed:
            release_task_lock(task_id, lock_token)
            if execution is not None:
                _fail_pending_execution(execution, '任务正在执行中，不能重复执行')
            return {'status': 'failed', 'message': '任务正在执行中，不能重复执行'}
        task.refresh_from_db()

        # 4. 创建执行历史记录（携带触发上下文，CI执行可按commit/PR追溯）
        if execution is None:
            execution = ExecutionHistory.objects.create(
                task=task,
                environment=task.environment,
                executor=user,
                status='running',
                trigger_source=trigger_context.get('trigger_source', 'manual'),
                commit_sha=trigger_context.get('commit_sha'),
                pr_number=trigger_context.get('pr_number'),
                repo_url=trigger_context.get('repo_url'),
                branch=trigger_context.get('branch'),
            )
        else:
            # 复用pending记录：补齐运行态信息后置为running
            execution.environment = execution.environment or task.environment
            execution.trigger_source = trigger_context.get('trigger_source', execution.trigger_source)
            execution.commit_sha = trigger_context.get('commit_sha') or execution.commit_sha
        execution.status = 'running'
        execution.start_time = timezone.now()
        execution.save()
        
        # 5. 记录开始日志
        log_info_with_context(
            execution=execution,
            message=f'开始执行任务: {task.name}',
            context={
                'task_id': task_id,
                'task_name': task.name,
                'user_id': user_id,
                'script_path': task.script_path,
                'environment_id': task.environment.id if task.environment else None,
                'timeout': task.timeout
            }
        )
        
        # 6. 获取超时时间
        timeout_seconds = task.timeout if task.timeout else 1800  # 默认30分钟
        log_info_with_context(
            execution=execution,
            message=f'任务超时时间设置为: {timeout_seconds} 秒',
            context={'timeout': timeout_seconds}
        )
        
        # 7. 构建执行命令（script_path已通过serializer白名单校验，仍做quote防御）
        # Allure结果目录按execution隔离，避免并发执行互相覆盖
        script_path = task.script_path
        local_result_dir = f'./result_{execution.id}'
        local_junit_xml = f'./junit_{execution.id}.xml'
        execution_command = f"pytest {shlex.quote(script_path)} --alluredir={shlex.quote(local_result_dir)} --clean-alluredir --junitxml={shlex.quote(local_junit_xml)} -v"
        # 本地执行用列表参数（不走shell），杜绝注入面
        execution_command_args = [sys.executable, '-m', 'pytest', script_path,
                                  f'--alluredir={local_result_dir}', '--clean-alluredir',
                                  f'--junitxml={local_junit_xml}', '-v']
        
        # 设置执行环境
        env = os.environ.copy()
        if task.environment and task.environment.variables:
            env.update(task.environment.variables)
        
        exit_code = None
        stdout = ''
        stderr = ''
        watchdog = None

        # 8. 执行命令（带超时控制）
        try:
            if task.environment and task.environment.executor_ip and task.environment.executor_username:
                # 远程执行
                log_info_with_context(
                    execution=execution,
                    message=f'开始在远程执行机 {task.environment.executor_ip} 上执行任务',
                    context={
                        'executor_ip': task.environment.executor_ip,
                        'executor_port': task.environment.executor_port,
                        'executor_username': task.environment.executor_username,
                        'docker_image': task.environment.docker_image,
                        'environment_id': task.environment.id
                    }
                )
                
                # 远程执行：超时记录警告，但未确认远端退出前仍保持互斥。
                import concurrent.futures
                executor = concurrent.futures.ThreadPoolExecutor()
                future = executor.submit(execute_task_on_remote, task, task.environment, execution)
                # 远程无本地进程可终止，看门狗只做锁续期（停止标志由用户在执行机侧感知）
                watchdog = _start_lock_watchdog(task_id, execution.id, lock_token, lock_ttl, process=None)
                try:
                    success, stdout, stderr = future.result(timeout=timeout_seconds)
                    if success:
                        exit_code = 0
                        log_info_with_context(
                            execution=execution,
                            message=f'远程执行成功',
                            context={'success': True, 'exit_code': 0}
                        )
                    else:
                        exit_code = 1
                        log_error_with_stack(
                            execution=execution,
                            message=f'远程执行失败',
                            exception=Exception(stderr if stderr else '未知错误'),
                            context={'stdout': stdout[:500] if stdout else '', 'stderr': stderr[:500] if stderr else ''}
                        )
                except concurrent.futures.TimeoutError:
                    exit_code = -1
                    log_error_with_stack(
                        execution=execution,
                        message=f'任务执行超时（{timeout_seconds}秒）',
                        exception=Exception('任务执行超时'),
                        context={'timeout': timeout_seconds}
                    )
                    log_warning_with_context(
                        execution=execution,
                        message='远程任务已超时，仍等待远程执行退出；未确认终止前保留互斥，需在执行机确认/清理',
                        context={'executor_ip': task.environment.executor_ip,
                                 'timeout': timeout_seconds}
                    )
                finally:
                    # 未确认远程命令退出时继续保有锁，不能允许下一次执行覆盖工作目录。
                    if not future.done():
                        log_warning_with_context(execution, '等待远程线程结束以保持任务互斥；远程取消尚未实现')
                    executor.shutdown(wait=True, cancel_futures=True)
            else:
                # 本地执行（带超时）
                # git任务先本地拉代码（CI场景按触发commit精确checkout）
                if task.git_repo and task.script_source == 'git':
                    commit_sha = (trigger_context.get('commit_sha')
                                  if trigger_context.get('trigger_source') == 'webhook' else None)
                    log_info_with_context(
                        execution=execution,
                        message=f'开始本地Git拉取: {task.git_repo}',
                        context={'git_repo': task.git_repo, 'commit_sha': commit_sha}
                    )
                    from .local_git import LocalGitService
                    git_ok, git_result = LocalGitService.clone_or_pull_local(
                        task, commit_sha=commit_sha)
                    if not git_ok:
                        exit_code = 1
                        stderr = f'本地Git拉取失败: {git_result}'
                        log_error_with_stack(
                            execution=execution,
                            message='本地Git拉取失败',
                            exception=Exception(git_result),
                            context={'git_repo': task.git_repo}
                        )
                    else:
                        # 脚本路径切到本地仓库内，pytest 在仓库根执行
                        script_path = task.script_path

                if exit_code is None:
                    log_info_with_context(
                        execution=execution,
                        message='开始本地执行任务',
                        context={'script_path': script_path}
                    )
                    # 执行工作目录：git任务在仓库根，否则项目根；
                    # junit/allure 用绝对路径避免cwd改变后写到别处
                    exec_cwd = git_result if task.git_repo and task.script_source == 'git' else None
                    base_dir = str(settings.BASE_DIR)
                    abs_junit = os.path.join(base_dir, f'junit_{execution.id}.xml')
                    abs_result = os.path.join(base_dir, f'result_{execution.id}')
                    # 重建执行参数（script_path可能已被Git步骤改写）
                    script_paths = shlex.split(script_path)
                    exec_args = [sys.executable, '-m', 'pytest', *script_paths,
                                 f'--alluredir={abs_result}', '--clean-alluredir',
                                 f'--junitxml={abs_junit}', '-v']
                    process = subprocess.Popen(
                        exec_args,
                        shell=False,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        env=env,
                        cwd=exec_cwd
                    )

                    # 存储进程ID，用于可能的终止操作
                    task_processes[execution.id] = process

                    # 启动锁续期+停止标志看门狗（stop请求可能在另一个worker进程）
                    watchdog = _start_lock_watchdog(
                        task_id, execution.id, lock_token, lock_ttl, process=process)

                    try:
                        stdout, stderr = process.communicate(timeout=timeout_seconds)
                        exit_code = process.returncode

                        # 解析本地junitxml用例统计（文件存在才有）
                        summary = _parse_local_junit(abs_junit)
                        if summary:
                            ExecutionHistory.objects.filter(id=execution.id).update(test_summary=summary)
                            log_info_with_context(
                                execution=execution,
                                message='用例统计已记录',
                                context={'test_summary': summary}
                            )

                        log_info_with_context(
                            execution=execution,
                            message='本地执行完成',
                            context={'exit_code': exit_code, 'stdout_length': len(stdout), 'stderr_length': len(stderr)}
                        )
                    except subprocess.TimeoutExpired:
                        # 超时处理
                        kill_process_tree(process.pid)
                        exit_code = -1
                        stdout = ''
                        stderr = f'任务执行超时（{timeout_seconds}秒）'

                        log_error_with_stack(
                            execution=execution,
                            message=f'任务执行超时（{timeout_seconds}秒）',
                            exception=Exception('任务执行超时'),
                            context={'timeout': timeout_seconds}
                        )
        except Exception as e:
            exit_code = 1
            stderr = str(e)
            log_error_with_stack(
                execution=execution,
                message=f'执行过程异常',
                exception=e,
                context={'error': str(e)}
            )
        
        # 9. 记录输出日志
        if stdout:
            # 按行分割并记录
            lines = [line.strip() for line in stdout.split('\n') if line.strip()]
            if lines:
                log_info_with_context(
                    execution=execution,
                    message=f'标准输出日志（共{len(lines)}行）',
                    context={
                        'stdout_line_count': len(lines),
                        'stdout_preview': lines[:10],  # 前10行预览
                        'stdout_total_length': len(stdout)
                    }
                )
        
        if stderr:
            lines = [line.strip() for line in stderr.split('\n') if line.strip()]
            if lines:
                log_with_context(
                    execution=execution,
                    level='ERROR',
                    message=f'错误输出日志（共{len(lines)}行）',
                    context={
                        'stderr_line_count': len(lines),
                        'stderr_preview': lines[:10],  # 前10行预览
                        'stderr_total_length': len(stderr)
                    }
                )
        
        # 10. 更新执行状态
        # 看门狗/外部终止后进程退出码不定，只要停止请求生效就按stopped归类
        if exit_code != -1 and should_stop(task_id):
            exit_code = -2  # 停止状态码
        if exit_code == 0:
            final_status = 'success'
            log_info_with_context(
                execution=execution,
                message=f'任务执行成功，退出码: {exit_code}',
                context={'exit_code': exit_code, 'status': final_status}
            )
        elif exit_code == -1:
            final_status = 'timeout'
            log_warning_with_context(
                execution=execution,
                message=f'任务执行超时，退出码: {exit_code}',
                context={'exit_code': exit_code, 'status': final_status, 'timeout': timeout_seconds}
            )
        elif exit_code == -2:
            final_status = 'stopped'
            log_warning_with_context(
                execution=execution,
                message='任务已按用户请求停止',
                context={'exit_code': exit_code, 'status': final_status}
            )
        else:
            final_status = 'failed'
            log_error_with_stack(
                execution=execution,
                message=f'任务执行失败，退出码: {exit_code}',
                exception=Exception(stderr),
                context={'exit_code': exit_code, 'status': final_status}
            )
        
        # 11. 更新执行历史（CAS：仅running可流转到终态，防止覆盖stop已写入的stopped）
        execution.end_time = timezone.now()
        if execution.start_time:
            execution.duration = (execution.end_time - execution.start_time).total_seconds()
        rows = ExecutionHistory.objects.filter(
            id=execution.id, status='running'
        ).update(
            status=final_status, end_time=execution.end_time,
            duration=execution.duration, exit_code=exit_code)
        if not rows:
            # stop任务已把本次执行置为stopped，以DB为准，不覆盖
            execution.refresh_from_db()
            final_status = execution.status
            log_warning_with_context(
                execution=execution,
                message=f'执行结果已被停止流程写入（status={final_status}），保留停止态',
                context={'exit_code': exit_code}
            )

        # 12. 更新任务状态（CAS：仅running可流转到终态，防止覆盖stop请求或并发执行的结果）
        AutomationTask.objects.filter(
            id=task_id, status='running'
        ).update(status=final_status, updated_at=timezone.now())

        # 13. 生成Allure报告（结果目录按execution隔离；失败/超时也有部分结果可出报告）
        if task.enable_allure and final_status in ('success', 'failed', 'timeout', 'stopped'):
            generate_allure_report.delay(execution.id)
        
        # 14. 记录完成日志
        log_info_with_context(
            execution=execution,
            message=f'任务执行流程完成，状态: {final_status}',
            context={
                'status': final_status,
                'exit_code': exit_code,
                'duration': execution.duration,
                'has_report': task.enable_allure and final_status == 'success'
            }
        )
        
        return {'status': final_status, 'exit_code': exit_code, 'duration': execution.duration}

    except Exception as e:
        # 记录异常
        if execution:
            log_error_with_stack(
                execution=execution,
                message=f'任务执行流程异常',
                exception=e,
                context={'task_id': task_id, 'user_id': user_id, 'status': 'error'}
            )
            execution.status = 'error'
            execution.end_time = timezone.now()
            execution.save()

        if task:
            # CAS：若任务已被并发置为stopped等状态则不覆盖
            AutomationTask.objects.filter(
                id=task_id, status='running'
            ).update(status='error', updated_at=timezone.now())

        return {'status': 'error', 'message': str(e)}

    finally:
        # 15. 清理资源
        _stop_lock_watchdog(watchdog)
        # 进程表以execution.id为键（同一任务的两次执行是两个不同进程），
        # 只清理本次execution的进程记录，不能按task_id误删其他执行的进程
        if execution is not None and execution.id in task_processes:
            del task_processes[execution.id]
        # 停止标志由执行流程持有：结束即清，避免遗留标志卡住下一次执行
        if lock_token:
            clear_stop_flag(task_id)
            release_task_lock(task_id, lock_token)


@shared_task
def trigger_from_webhook(delivery_id):
    """处理webhook投递：找到绑定任务并触发执行（一个事件可触发多个任务）

    执行人记录为任务创建者；同PR旧执行不撤销（阶段二做superseded标记）。
    """
    from .models import WebhookDelivery
    try:
        delivery = WebhookDelivery.objects.select_related('config').get(id=delivery_id)
    except WebhookDelivery.DoesNotExist:
        logger.warning('webhook投递记录不存在: %s', delivery_id)
        return {'status': 'failed', 'message': 'delivery不存在'}

    config = delivery.config
    tasks = list(config.tasks.filter(status__in=['pending', 'success', 'failed', 'error', 'stopped']))
    if not tasks:
        delivery.status = 'ignored'
        delivery.detail = '配置未绑定任何可执行任务'
        delivery.save(update_fields=['status', 'detail'])
        return {'status': 'ignored', 'message': '无绑定任务'}

    triggered = []
    for task in tasks:
        # 执行人用任务创建者（webhook无对应用户）
        result = execute_automation_task.delay(
            task.id, task.created_by_id,
            trigger_context={
                'trigger_source': 'webhook',
                'commit_sha': delivery.commit_sha,
                'pr_number': delivery.pr_number,
                'repo_url': config.repo_url,
                'branch': delivery.branch,
            })
        triggered.append({'task_id': task.id, 'task_name': task.name, 'celery_id': result.id})

    delivery.triggered_tasks = triggered
    delivery.save(update_fields=['triggered_tasks'])
    logger.info('webhook触发完成: delivery=%s tasks=%s', delivery_id,
                [t['task_name'] for t in triggered])
    return {'status': 'accepted', 'triggered': triggered}


@shared_task
def stop_automation_task(task_id, user_id):
    """停止自动化测试任务（可能运行在另一个worker进程）

    停止标志写Redis（跨进程可见，由执行方读后自行终止进程并清理标志），
    本进程内能直接够到的本地进程立即终止。
    """
    try:
        task = AutomationTask.objects.get(id=task_id)
        user = User.objects.get(id=user_id)

        # 检查任务是否正在执行
        if task.status != 'running':
            return {'status': 'failed', 'message': '任务未在执行中，无法停止'}

        # 设置停止标志（Redis共享，执行方worker读取后终止进程）
        set_stop_flag(task_id)

        # 获取正在执行的执行记录
        execution = ExecutionHistory.objects.filter(
            task=task,
            status='running'
        ).first()

        if execution:
            # 记录停止日志
            log_info_with_context(
                execution=execution,
                message=f'用户 {user.username} 请求停止任务',
                context={'task_id': task_id, 'user_id': user_id, 'username': user.username}
            )

            # 终止本进程内的本地进程（同worker场景）；跨worker场景由执行方看门狗读标志终止
            process = task_processes.get(execution.id)
            if process is not None:
                try:
                    kill_process_tree(process.pid)
                    log_info_with_context(
                        execution=execution,
                        message='进程已终止',
                        context={'pid': process.pid}
                    )
                except Exception as e:
                    log_error_with_stack(
                        execution=execution,
                        message='终止进程失败（执行进程在另一worker或已退出）',
                        exception=e,
                        context={'pid': process.pid}
                    )
            else:
                log_info_with_context(
                    execution=execution,
                    message='本worker无该执行的本地进程，已置停止标志，等待执行方worker检测并终止',
                    context={'execution_id': execution.id}
                )

            # 只有执行方确认子进程退出后才写入 stopped，停止请求不伪造终态。
            log_info_with_context(execution, '停止请求已登记，等待执行方确认进程退出')

        return {'status': 'pending', 'message': '停止请求已登记，等待执行方确认'}

    except AutomationTask.DoesNotExist:
        return {'status': 'failed', 'message': '任务不存在'}
    except Exception as e:
        return {'status': 'error', 'message': str(e)}


@shared_task

def generate_allure_report(execution_id):
    """生成Allure报告"""
    try:
        execution = ExecutionHistory.objects.get(id=execution_id)
        task = execution.task
        environment = execution.environment
        
        # 记录开始生成报告
        log_info_with_context(
            execution=execution,
            message='开始生成Allure报告',
            context={'execution_id': execution_id, 'report_type': 'allure'}
        )
        
        # 构建报告路径（存储在media目录下，便于Web访问）
        report_dir = os.path.join(settings.MEDIA_ROOT, 'reports', 'allure', str(execution.id))
        # 确保报告目录存在
        os.makedirs(report_dir, exist_ok=True)
        
        # 生成报告（根据执行环境选择不同的方式）
        if environment and environment.executor_ip and environment.executor_username:
            # 远程执行，需要从远程复制Allure结果
            log_info_with_context(
                execution=execution,
                message='远程执行环境，开始从远程复制Allure结果',
                context={'executor_ip': environment.executor_ip, 'execution_id': execution_id}
            )
            
            # 构建远程Allure结果目录路径（按execution隔离，与services.py执行时的alluredir一致）
            repo_name = task.git_repo.split('/')[-1].replace('.git', '') if task.git_repo else 'Auto_Test'
            remote_result_dir = f'/opt/automation/repos/{repo_name}/result_{execution.id}'
            
            # 连接到远程执行机
            from .services import SSHService
            ssh_service = SSHService(environment=environment, execution=execution)
            
            if ssh_service.connect():
                try:
                    # 检查远程Allure结果目录是否存在
                    check_cmd = f'ls -la {shlex.quote(remote_result_dir)}'
                    success, stdout, stderr = ssh_service.execute_command(check_cmd)

                    if success and 'No such file or directory' not in stderr:
                        # 压缩远程Allure结果
                        remote_zip = f'allure_result_{execution.id}.zip'
                        # 在Docker容器中执行zip命令，这样只会压缩本次执行的结果
                        container_name = f'automation-{execution.environment.id}'
                        zip_cmd = f'docker exec {shlex.quote(container_name)} bash -c {shlex.quote("cd " + remote_result_dir + " && zip -r " + remote_zip + " .")}'
                        success, stdout, stderr = ssh_service.execute_command(zip_cmd)

                        if success:
                            # 下载压缩文件到本地
                            import tempfile
                            # 使用临时目录来存储下载的文件
                            with tempfile.TemporaryDirectory() as temp_dir:
                                local_zip = os.path.join(temp_dir, f'allure_result_{execution.id}.zip')
                                from scp import SCPClient
                                scp = SCPClient(ssh_service.client.get_transport())
                                # 从容器中复制文件到宿主机
                                copy_cmd = f'docker cp {shlex.quote(container_name + ":" + remote_result_dir + "/" + remote_zip)} {shlex.quote(remote_result_dir + "/")}'
                                success_copy, stdout_copy, stderr_copy = ssh_service.execute_command(copy_cmd)
                                if success_copy:
                                    # 从宿主机下载文件
                                    scp.get(f'{remote_result_dir}/{remote_zip}', local_zip)
                                else:
                                    raise Exception(f'从容器复制文件失败: {stderr_copy}')
                                scp.close()

                                # 解压到本地临时目录
                                import zipfile
                                with zipfile.ZipFile(local_zip, 'r') as zip_ref:
                                    zip_ref.extractall(temp_dir)

                                # 执行Allure命令生成报告
                                subprocess.run(
                                    ['allure', 'generate', temp_dir, '-o', report_dir, '--clean'],
                                    capture_output=True,
                                    text=True,
                                    check=True,
                                    timeout=300
                                )

                            # 删除远程临时文件
                            ssh_service.execute_command(f'rm -f {shlex.quote(remote_result_dir + "/" + remote_zip)}')
                            
                            # 创建报告记录
                            report = Report.objects.create(
                                execution=execution,
                                report_type='allure',
                                report_path=report_dir,
                                report_url=f'/api/automation/reports/{execution.id}/download/',  # 临时URL，稍后更新
                                summary={
                                    'generated_at': datetime.now().isoformat(),
                                    'report_path': report_dir
                                }
                            )
                            
                            # 更新报告URL为正确的预览URL
                            report.report_url = f'/api/automation/reports/{report.id}/preview/'
                            report.save()
                            
                            Log.objects.create(
                                execution=execution,
                                level='INFO',
                                message=json.dumps({
                                    'message': f'Allure报告生成成功（远程执行）',
                                    'timestamp': datetime.now().isoformat(),
                                    'level': 'INFO',
                                    'context': {'report_dir': report_dir, 'executor_ip': environment.executor_ip}
                                }, ensure_ascii=False)
                            )
                        else:
                            log_warning_with_context(
                                execution=execution,
                                message='压缩远程Allure结果失败',
                                context={'remote_result_dir': remote_result_dir, 'error': stderr}
                            )
                    else:
                        log_warning_with_context(
                            execution=execution,
                            message='远程Allure结果目录不存在，跳过报告生成',
                            context={'remote_result_dir': remote_result_dir, 'error': stderr}
                        )
                finally:
                    ssh_service.close()
            else:
                log_warning_with_context(
                    execution=execution,
                    message='无法连接到远程执行机，跳过报告生成',
                    context={'executor_ip': environment.executor_ip}
                )
        else:
            # 本地执行，直接使用本地Allure结果（按execution隔离的目录）
            result_dir = os.path.join(settings.BASE_DIR, f'result_{execution.id}')
            if os.path.exists(result_dir):
                # 执行Allure命令生成报告
                subprocess.run(
                    ['allure', 'generate', result_dir, '-o', report_dir, '--clean'],
                    capture_output=True,
                    text=True,
                    check=True,
                    timeout=300
                )
                
                # 创建报告记录
                report = Report.objects.create(
                    execution=execution,
                    report_type='allure',
                    report_path=report_dir,
                    report_url=f'/api/automation/reports/{execution.id}/download/',  # 临时URL，稍后更新
                    summary={
                        'generated_at': datetime.now().isoformat(),
                        'report_path': report_dir
                    }
                )
                
                # 更新报告URL为正确的预览URL
                report.report_url = f'/api/automation/reports/{report.id}/preview/'
                report.save()
                
                Log.objects.create(
                    execution=execution,
                    level='INFO',
                    message=json.dumps({
                        'message': f'Allure报告生成成功（本地执行）',
                        'timestamp': datetime.now().isoformat(),
                        'level': 'INFO',
                        'context': {'report_dir': report_dir}
                    }, ensure_ascii=False)
                )
            else:
                log_warning_with_context(
                    execution=execution,
                    message='Allure结果目录不存在，跳过报告生成',
                    context={'result_dir': result_dir, 'execution_id': execution_id}
                )
            
    except Exception as e:
        if 'execution' in locals():
            log_error_with_stack(
                execution=execution,
                message=f'生成Allure报告异常',
                exception=e,
                context={'execution_id': execution_id, 'report_type': 'allure'}
            )
