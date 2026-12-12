import math
import os
import socket
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from flask import Flask, jsonify, request

app = Flask(__name__)

APP_VERSION = os.getenv("APP_VERSION", "1.0")


def is_prime(n: int) -> bool:
    if n < 2:
        return False
    if n % 2 == 0:
        return n == 2
    limit = math.isqrt(n)
    for i in range(3, limit + 1, 2):
        if n % i == 0:
            return False
    return True


def calculate_primes_for_duration(duration: float) -> tuple[int, float]:
    start_time = time.perf_counter()
    count = 0
    candidate = 2
    while (time.perf_counter() - start_time) < duration:
        if is_prime(candidate):
            count += 1
        candidate += 1
    elapsed = round(time.perf_counter() - start_time, 2)
    return count, elapsed


@app.route("/api/message", methods=["GET"])
def api_message():
    return jsonify({
        "message": "Hello from Python v2.0!",
        "application": "Kubernetes homework",
    })


@app.route("/api/info", methods=["GET"])
def api_info():
    return jsonify({
        "hostname": socket.gethostname(),
        "version": APP_VERSION,
    })


@app.route("/api/compute", methods=["GET"])
def api_compute():
    raw_seconds = request.args.get("seconds", default="5")
    try:
        seconds = float(raw_seconds)
    except ValueError:
        seconds = 5.0

    seconds = max(0.1, min(seconds, 15.0))
    primes_found, elapsed = calculate_primes_for_duration(seconds)

    return jsonify({
        "hostname": socket.gethostname(),
        "execution time": elapsed,
        "calculation": "prime numbers",
        "result": primes_found,
    })


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "healthy"}), 200


def send_single_compute_request(backend_url: str, duration: float) -> str:
    url = f"{backend_url.rstrip('/')}/api/compute"
    try:
        resp = requests.get(url, params={"seconds": duration}, timeout=duration + 10)
        resp.raise_for_status()
        data = resp.json()
        return (
            f"OK | host={data.get('hostname')} | "
            f"time={data.get('execution time')}s | result={data.get('result')}"
        )
    except Exception as exc:
        return f"ERROR | {exc}"


def run_load_generator():
    backend_url = os.getenv("BACKEND_URL", "http://python-backend:5000")
    request_interval = float(os.getenv("REQUEST_INTERVAL", "1"))
    compute_duration = float(os.getenv("COMPUTE_DURATION", "5"))
    concurrent_requests = int(os.getenv("CONCURRENT_REQUESTS", "3"))

    print(
        f"[LoadGenerator] Indítás: BACKEND_URL={backend_url}, "
        f"REQUEST_INTERVAL={request_interval}s, "
        f"COMPUTE_DURATION={compute_duration}s, "
        f"CONCURRENT_REQUESTS={concurrent_requests}",
        flush=True,
    )

    while True:
        batch_start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=concurrent_requests) as executor:
            futures = [
                executor.submit(send_single_compute_request, backend_url, compute_duration)
                for _ in range(concurrent_requests)
            ]
            for future in as_completed(futures):
                print(f"[LoadGenerator] {future.result()}", flush=True)

        batch_elapsed = round(time.perf_counter() - batch_start, 2)
        print(
            f"[LoadGenerator] Batch kész ({batch_elapsed}s), várakozás: {request_interval}s...",
            flush=True,
        )
        time.sleep(request_interval)


if __name__ == "__main__":
    mode = os.getenv("APP_MODE", "server").strip().lower()
    if mode == "load-generator":
        run_load_generator()
    elif mode == "server":
        app.run(host="0.0.0.0", port=5000)
    else:
        raise ValueError(f"Ismeretlen APP_MODE érték: {mode}")
