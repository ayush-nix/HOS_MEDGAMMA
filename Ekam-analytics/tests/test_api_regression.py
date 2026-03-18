import os
import pytest
import requests

API_URL = "http://localhost:5000"

@pytest.fixture(scope="module")
def setup_dataset():
    # Upload a small clean dataset for testing all downstream endpoints
    test_file = "tests/fixtures/small_clean.csv"
    if not os.path.exists(test_file):
        pytest.skip(f"Fixture {test_file} not found.")
        
    with open(test_file, "rb") as f:
        response = requests.post(f"{API_URL}/api/upload", files={"file": ("small_clean.csv", f, "text/csv")})
        
    assert response.status_code in (200, 201)
    data = response.json()
    assert data["success"] is True
    file_id = data["file_id"]
    yield file_id

    # Cleanup after tests
    del_response = requests.delete(f"{API_URL}/api/dataset/{file_id}")
    assert del_response.status_code == 200

def test_landing_page():
    response = requests.get(API_URL + "/")
    assert response.status_code == 200
    assert b"Ekam" in response.content

def test_list_datasets(setup_dataset):
    response = requests.get(API_URL + "/api/datasets")
    assert response.status_code == 200
    datasets = response.json()
    assert len(datasets) > 0
    assert any(d["id"] == setup_dataset for d in datasets)

def test_overview(setup_dataset):
    response = requests.get(f"{API_URL}/api/dataset/{setup_dataset}/overview")
    assert response.status_code == 200
    data = response.json()
    assert "columns" in data
    assert "overview" in data
    assert data["overview"]["rows"] > 0
    assert data["overview"]["cols"] > 0

def test_quality(setup_dataset):
    response = requests.get(f"{API_URL}/api/dataset/{setup_dataset}/quality")
    assert response.status_code == 200
    data = response.json()
    assert "score" in data
    assert "grade" in data  # fixed from letter_grade

def test_stats(setup_dataset):
    response = requests.get(f"{API_URL}/api/dataset/{setup_dataset}/stats")
    assert response.status_code == 200
    data = response.json()
    assert "numeric" in data or "categorical" in data

def test_sample(setup_dataset):
    response = requests.get(f"{API_URL}/api/dataset/{setup_dataset}/sample?n=5")
    assert response.status_code == 200
    data = response.json()
    assert "columns" in data
    assert "data" in data
    assert len(data["data"]) <= 5

def test_correlations(setup_dataset):
    response = requests.get(f"{API_URL}/api/dataset/{setup_dataset}/correlations")
    assert response.status_code == 200
    data = response.json()
    # It might be empty if dataset has no numeric cols, but it returns a dict
    assert isinstance(data, dict)

def test_export_pdf(setup_dataset):
    response = requests.get(f"{API_URL}/api/dataset/{setup_dataset}/export-pdf")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    # Basic check to see if we got PDF bytes
    assert response.content.startswith(b"%PDF")

def test_delete_dataset(setup_dataset):
    # Tested in fixture teardown, but we can test invalid deletion here
    response = requests.delete(f"{API_URL}/api/dataset/invalid_id_999")
    assert response.status_code == 404

def test_dataset_not_found():
    response = requests.get(f"{API_URL}/api/dataset/invalid_id_999/overview")
    assert response.status_code == 404
