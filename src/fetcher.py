import os
import requests


def fetch_reed_jobs(
    queries: list[str],
    location: str = "London",
    distance_miles: int = 15,
    results_to_take: int = 50,
) -> list[dict]:
    api_key = os.getenv("REED_API_KEY")
    if not api_key:
        raise ValueError("Falta REED_API_KEY en las variables de entorno.")

    seen_ids = set()
    all_jobs = []
    base_url = "https://www.reed.co.uk/api/1.0/search"

    for query in queries:
        params = {
            "keywords": query,
            "locationName": location,
            "distanceFromLocation": distance_miles,
            "partTime": "true",
            "permanent": "true",  # exclude B2B/contract
            "resultsToTake": results_to_take,
        }
        resp = requests.get(base_url, params=params, auth=(api_key, ""), timeout=15)
        resp.raise_for_status()
        data = resp.json()

        for item in data.get("results", []):
            job_id = str(item.get("jobId"))
            if job_id not in seen_ids:
                seen_ids.add(job_id)
                all_jobs.append({
                    "id": job_id,
                    "title": item.get("jobTitle", ""),
                    "company": item.get("employerName", "Unknown"),
                    "location": item.get("locationName", ""),
                    "salary_min": item.get("minimumSalary"),
                    "salary_max": item.get("maximumSalary"),
                    "description": item.get("jobDescription", ""),
                    "redirect_url": item.get("jobUrl", ""),
                    "created": item.get("date", ""),
                    "matched_query": query,
                })

    return all_jobs