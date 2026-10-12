from fastapi.testclient import TestClient


def test_create_project(client: TestClient, tmp_path, monkeypatch):
    from app.services import project_service

    for method in (
        "repository_path",
        "upload_path",
        "vectorstore_path",
        "logs_path",
        "temp_path",
    ):
        monkeypatch.setattr(
            project_service.storage,
            method,
            lambda project_id, method=method: tmp_path / method / project_id,
        )

    response = client.post(
        "/api/v1/projects/",
        json={"name": "Test Project", "description": "Current API contract"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["data"]["name"] == "Test Project"
    assert body["data"]["slug"].startswith("test-project-")


def test_list_projects(client: TestClient, test_project):
    response = client.get("/api/v1/projects/")

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert [item["id"] for item in body["data"]] == [str(test_project.id)]


def test_get_project(client: TestClient, test_project):
    response = client.get(f"/api/v1/projects/{test_project.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["id"] == str(test_project.id)


def test_patch_project(client: TestClient, test_project):
    response = client.patch(
        f"/api/v1/projects/{test_project.id}",
        json={"name": "Updated Project"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["name"] == "Updated Project"


def test_delete_project(client: TestClient, test_project):
    response = client.delete(f"/api/v1/projects/{test_project.id}")

    assert response.status_code == 200
    assert response.json()["success"] is True


def test_get_missing_project(client: TestClient):
    response = client.get("/api/v1/projects/not-a-uuid")

    assert response.status_code == 404


def test_create_project_requires_name(client: TestClient):
    response = client.post("/api/v1/projects/", json={"description": "Missing name"})

    assert response.status_code == 422
