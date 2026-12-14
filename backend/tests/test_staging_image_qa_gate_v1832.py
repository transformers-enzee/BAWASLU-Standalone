"""Verify the new packaging target never bypasses the same-commit backend gate."""
from pathlib import Path

def test_staging_publisher_requires_backend_and_keeps_manual_docker_gate():
    root=Path(__file__).resolve().parents[2]
    workflow=(root/'.github/workflows/bawaslu-staging-image.yml').read_text()
    docker=(root/'Dockerfile').read_text()
    assert 'needs: backend-regression' in workflow
    assert 'run: pytest -q' in workflow
    assert 'target: runtime' in workflow
    assert 'FROM runtime AS verified' in docker
    assert 'COPY --from=backend-qa /tmp/bawaslu-backend-qa-passed' in docker
    backend_stage=docker.split(' AS backend-base',1)[1].split('FROM backend-base AS backend-qa',1)[0]
    assert backend_stage.index('RUN pip install') < backend_stage.index('ARG BAWASLU_BUILD_VERSION')
    assert 'BAWASLU_DEV1_DISPOSABLE_POSTGRES' in workflow
    assert 'postgres:16' in workflow
    assert 'ENV BAWASLU_STARTUP_READ_ONLY=1' in docker
