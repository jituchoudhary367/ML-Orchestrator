import pytest
from fastapi.testclient import TestClient

def test_health_check(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "ML Orchestrator AI"}

def test_register_user(client: TestClient):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "newuser@example.com",
            "password": "strongpassword123",
            "name": "New User"
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "newuser@example.com"
    assert data["user"]["role"] == "developer"

def test_login_user(client: TestClient):
    # Register first
    client.post(
        "/api/v1/auth/register",
        json={"email": "loginuser@example.com", "password": "password", "name": "Login"}
    )
    
    # Then login
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "loginuser@example.com", "password": "password"}
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["user"]["email"] == "loginuser@example.com"

def test_get_me(client: TestClient, test_user_token: str):
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": test_user_token}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "test@example.com"

def test_unauthorized_access(client: TestClient):
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["detail"] == "Not authenticated"
