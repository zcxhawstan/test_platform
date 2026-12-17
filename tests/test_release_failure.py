from tests.test_deployment import artifact_dir, sandbox, deploy_env, run_bash, RELEASE_SH


def test_release_health_failure_never_marks_success(sandbox, artifact_dir):
    env = deploy_env(sandbox)
    env['STUB_HTTP_CODE'] = '503'
    # 跳过等待间隔，只验证失败状态，不依赖时间流逝。
    sleeper = sandbox['stub'] / 'sleep'
    sleeper.write_text('#!/bin/bash\nexit 0\n')
    sleeper.chmod(0o755)
    response = run_bash(RELEASE_SH, ['deploy', str(artifact_dir), 'abc1234'], env=env)
    assert response.returncode != 0
    assert not (sandbox['app'] / 'releases' / 'abc1234' / '.deployed').exists()
    assert '发布健康检查失败' in response.stderr
