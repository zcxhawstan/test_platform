from tests.test_deployment import artifact_dir, sandbox, deploy_env, run_bash, RELEASE_SH


def test_release_missing_mysql_backup_configuration_is_rejected(sandbox, artifact_dir):
    env = deploy_env(sandbox)
    (sandbox['app'] / 'shared' / '.env').write_text('DEBUG=False\n')
    response = run_bash(RELEASE_SH, ['deploy', str(artifact_dir), 'abc1234'], env=env)
    assert response.returncode != 0
    assert '拒绝跳过备份' in response.stderr
    assert not (sandbox['app'] / 'state' / 'current').exists()
