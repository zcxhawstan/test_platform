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
from django.utils import timezone
from .models import AutomationTask, ExecutionHistory, Log, Report
from .services import execute_task_on_remote
from django.contrib.auth import get_user_model
from django.db import transaction

User = get_user_model()

logger = logging.getLogger(__name__)

import traceback

# 全局字典，用于存储正在执行的任务进程（仅本进程内的本地进程管理，非互斥用途）
task_processes = {}
stop_flags = {}  # 用于标记任务是否需要停止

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

def acquire_task_lock(task_id, ttl_seconds=7200):
    """获取任务分布式锁（Redis SET NX EX，跨worker进程互斥）

    ttl 防止worker崩溃后死锁；到期自动释放。
    Redis不可用时抛异常——锁失效宁可拒绝执行也不能放任并发。
    """
    from django.core.cache import cache
    key = f'automation:task_lock:{task_id}'
    added = cache.add(key, '1', timeout=ttl_seconds)
    return bool(added)

def release_task_lock(task_id):
    """释放任务分布式锁"""
    from django.core.cache import cache
    cache.delete(f'automation:task_lock:{task_id}')

def refresh_task_lock(task_id, ttl_seconds=7200):
    """续期任务锁（长任务执行期间防止锁过期被其他worker抢占）"""
    from django.core.cache import cache
    key = f'automation:task_lock:{task_id}'
    if cache.get(key) is not None:
        cache.touch(key, ttl_seconds)

def set_stop_flag(task_id):
    """设置停止标志"""
    stop_flags[task_id] = True

def clear_stop_flag(task_id):
    """清除停止标志"""
    if task_id in stop_flags:
        del stop_flags[task_id]

def should_stop(task_id):
    """检查是否需要停止"""
    return stop_flags.get(task_id, False)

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

@shared_task(bind=True, max_retries=0)
def execute_automation_task(self, task_id, user_id, trigger_context=None):
    """执行自动化测试任务（带超时控制和执行锁）

    trigger_context: CI触发上下文 {commit_sha, pr_number, repo_url, branch, trigger_source}
    """
    execution = None
    task = None
    trigger_context = trigger_context or {}

    try:
        # 1. 获取任务分布式锁（TTL=任务超时+10分钟buffer，防worker崩溃死锁）
        task = AutomationTask.objects.get(id=task_id)
        lock_ttl = (task.timeout or 1800) + 600
        try:
            locked = acquire_task_lock(task_id, ttl_seconds=lock_ttl)
        except Exception as e:
            return {'status': 'failed', 'message': f'任务锁服务不可用，拒绝执行: {e}'}
        if not locked:
            return {'status': 'failed', 'message': '任务正在执行中，请等待上一次执行完成'}

        user = User.objects.get(id=user_id)

        # 2. CAS原子抢占状态：仅当任务不在running时置为running，防止并发执行
        claimed = AutomationTask.objects.filter(
            id=task_id
        ).exclude(
            status='running'
        ).update(status='running', updated_at=timezone.now())
        if not claimed:
            release_task_lock(task_id)
            return {'status': 'failed', 'message': '任务正在执行中，不能重复执行'}
        task.refresh_from_db()

        # 4. 创建执行历史记录（携带触发上下文，CI执行可按commit/PR追溯）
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
        execution.start_time = timezone.now()
        execution.save(update_fields=['start_time'])
        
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
                
                # 远程执行（带超时）
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as executor:
                    future = executor.submit(execute_task_on_remote, task, task.environment, execution)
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
                        script_path = os.path.join(git_result, task.script_path)

                if exit_code is None:
                    log_info_with_context(
                        execution=execution,
                        message='开始本地执行任务',
                        context={'script_path': script_path}
                    )
                    # 执行工作目录：git任务在仓库根，否则项目根；
                    # junit/allure 用绝对路径避免cwd改变后写到别处
                    exec_cwd = (os.path.dirname(script_path)
                                if script_path and task.git_repo and task.script_source == 'git'
                                else None)
                    base_dir = exec_cwd or os.getcwd()
                    abs_junit = os.path.join(base_dir, f'junit_{execution.id}.xml')
                    abs_result = os.path.join(base_dir, f'result_{execution.id}')
                    # 重建执行参数（script_path可能已被Git步骤改写）
                    exec_args = [sys.executable, '-m', 'pytest', script_path,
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
        else:
            final_status = 'failed'
            log_error_with_stack(
                execution=execution,
                message=f'任务执行失败，退出码: {exit_code}',
                exception=Exception(stderr),
                context={'exit_code': exit_code, 'status': final_status}
            )
        
        # 11. 更新执行历史（test_summary已在步骤8单独update，这里save整对象）
        execution.status = final_status
        execution.end_time = timezone.now()
        if execution.start_time:
            execution.duration = (execution.end_time - execution.start_time).total_seconds()
        execution.exit_code = exit_code
        # 防止内存中旧对象的空test_summary覆盖步骤8已写入的统计
        execution.save(update_fields=['status', 'end_time', 'duration', 'exit_code'])
        
        # 12. 更新任务状态（CAS：仅running可流转到终态，防止覆盖stop请求或并发执行的结果）
        AutomationTask.objects.filter(
            id=task_id, status='running'
        ).update(status=final_status, updated_at=timezone.now())
        
        # 13. 生成Allure报告（如果启用）
        if task.enable_allure and final_status == 'success':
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
        if task_id in task_processes:
            del task_processes[task_id]
        clear_stop_flag(task_id)
        release_task_lock(task_id)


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
    """停止自动化测试任务"""
    try:
        task = AutomationTask.objects.get(id=task_id)
        user = User.objects.get(id=user_id)
        
        # 检查任务是否正在执行
        if task.status != 'running':
            return {'status': 'failed', 'message': '任务未在执行中，无法停止'}
        
        # 设置停止标志
        set_stop_flag(task_id)
        
        # 获取正在执行的进程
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
            
            # 终止进程
            if execution.id in task_processes:
                process = task_processes[execution.id]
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
                        message='终止进程失败',
                        exception=e
                    )
            
            # 更新执行历史
            execution.status = 'stopped'
            execution.end_time = timezone.now()
            if execution.start_time:
                execution.duration = (execution.end_time - execution.start_time).total_seconds()
            execution.exit_code = -2  # 停止状态码
            execution.save()
            
            # 记录停止完成日志
            log_info_with_context(
                execution=execution,
                message='任务已停止',
                context={'duration': execution.duration}
            )
        
        # 更新任务状态（CAS：仅running状态可置为stopped，避免覆盖其他worker刚写入的终态）
        AutomationTask.objects.filter(
            id=task_id, status='running'
        ).update(status='stopped', updated_at=timezone.now())

        # 释放锁
        release_task_lock(task_id)
        clear_stop_flag(task_id)
        
        return {'status': 'success', 'message': '任务已停止'}
        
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
        report_dir = f'media/reports/allure/{execution.id}'
        # 确保os模块可用
        import os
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
                            import os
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
                                    text=True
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
            result_dir = f'result_{execution.id}'
            if os.path.exists(result_dir):
                # 执行Allure命令生成报告
                subprocess.run(
                    ['allure', 'generate', result_dir, '-o', report_dir, '--clean'],
                    capture_output=True,
                    text=True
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
