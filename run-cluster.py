import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from httpx import HTTPError
from ollama import Client, ResponseError

source = sys.argv[1] if len(sys.argv) > 1 else "data/development-iteration.json"
if source not in ["data/development-iteration.json", "data/development-check.json"]:
    raise SystemExit("Choose development-iteration or development-check; held-out testing is separate.")
output = Path("results/cluster-parallel-v3-" + Path(source).stem)
output.mkdir(parents=True, exist_ok=True)
settings = json.loads(subprocess.check_output([sys.executable, "run-benchmark.py", "--settings"], text=True))
expected_conditions = set()
for method in settings["methods"]:
    budgets = settings["budgets"] if method in ["iterative", "fixed_evidence_review"] else [0]
    for budget in budgets:
        expected_conditions.add((method, budget, "menu"))

manifest = {"model_digest": None, "files": {}}
names = ["run-benchmark.py", "run-cluster.py", "run-cluster.sbatch", "score-results.py",
         "requirements.txt", "data/media-knowledge-graph-expanded.json", "data/development-iteration.json"]
if source not in names:
    names.append(source)
for name in names:
    manifest["files"][name] = hashlib.sha256(Path(name).read_bytes()).hexdigest()
hardware = subprocess.check_output(
    ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"], text=True).strip()
hardware += "\nCUDA_VISIBLE_DEVICES=" + os.environ.get("CUDA_VISIBLE_DEVICES", "")
client = Client(timeout=180)
server = None


def stop_server():
    global server
    if server is not None and server.poll() is None:
        server.terminate()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
    server = None


def start_server(workers):
    global server, client
    stop_server()
    print("Starting Ollama with", workers, "parallel requests", flush=True)
    env = dict(os.environ, OLLAMA_NUM_PARALLEL=str(workers), OLLAMA_KEEP_ALIVE="-1")
    with (output / ("ollama-" + str(workers) + ".log")).open("a", encoding="utf-8") as log:
        server = subprocess.Popen(["ollama", "serve"], env=env, stdout=log, stderr=subprocess.STDOUT)
    for attempt in range(30):
        if server.poll() is not None:
            raise RuntimeError("Ollama exited during startup.")
        try:
            Client(timeout=2).list()
            break
        except (ConnectionError, HTTPError, ResponseError):
            time.sleep(2)
    else:
        raise RuntimeError("Ollama did not become ready.")
    client = Client(timeout=180)
    try:
        client.show(settings["model"])
    except ResponseError as error:
        if error.status_code != 404:
            raise
        subprocess.run(["ollama", "pull", settings["model"]], check=True, timeout=900)
    client.generate(settings["model"], "OK", options={"num_ctx": settings["context_tokens"], "num_predict": 1})
    if not any(model.size and model.size_vram == model.size for model in client.ps().models):
        raise RuntimeError("The model does not fit entirely on the allocated GPU at this parallel setting.")
    subprocess.run(["ollama", "ps"], check=True)


def count_failures(run):
    failures = 0
    technical_errors = ["model_error", "context_limit", "output_limit"]
    for result in run["results"]:
        failed = result["stop_reason"] in technical_errors
        for call in result["calls"]:
            if call["error"] in technical_errors:
                failed = True
        if failed:
            failures += 1
    return failures


def run_questions(questions, folder, workers, questions_source, time_limit=None, diagnostic=False):
    folder.mkdir(parents=True, exist_ok=True)
    pending = []
    paths = []
    for number, question in enumerate(questions, start=1):
        question_path = folder / (str(number).zfill(3) + "-question.json")
        result_path = folder / (str(number).zfill(3) + "-run.json")
        paths.append(result_path)
        question_path.write_text(json.dumps([question], ensure_ascii=False), encoding="utf-8")
        run = None
        if result_path.exists():
            try:
                run = json.loads(result_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                run = None
            if run is None or not run["completed"]:
                result_path.rename(folder / (str(number).zfill(3) + "-partial-" + str(time.time_ns()) + ".json"))
                run = None
        if run is None:
            pending.append((question_path, result_path))

    new_questions = len(pending)
    started = time.monotonic()
    running = []
    try:
        while pending or running:
            if server.poll() is not None:
                raise RuntimeError("Ollama exited while questions were running.")
            if time_limit is not None and time.monotonic() - started >= time_limit:
                raise TimeoutError("Parallel comparison exceeded its time limit.")
            while pending and len(running) < workers:
                question_path, result_path = pending.pop(0)
                env = dict(os.environ, KG_PARALLEL_QUESTIONS=str(workers), KG_GPU_HARDWARE=hardware,
                           PYTHONUNBUFFERED="1", KG_DIAGNOSTIC="1" if diagnostic else "0")
                with result_path.with_suffix(".log").open("a", encoding="utf-8") as log:
                    process = subprocess.Popen(
                        [sys.executable, "-u", "run-benchmark.py", str(question_path), "development", str(result_path)],
                        env=env, stdout=log, stderr=subprocess.STDOUT)
                running.append((process, result_path))
            for process, path in running[:]:
                code = process.poll()
                if code is not None:
                    running.remove((process, path))
                    if code != 0:
                        raise RuntimeError("Question process failed; inspect " + str(path.with_suffix(".log")))
                    print("Completed question:", path, flush=True)
            if running:
                time.sleep(0.2)
    finally:
        for process, path in running:
            process.terminate()
        for process, path in running:
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    seconds = time.monotonic() - started
    combined = None
    question_runs = []
    failures = 0
    executed_calls = 0
    executed_input_tokens = 0
    executed_output_tokens = 0
    for question, path in zip(questions, paths):
        run = json.loads(path.read_text(encoding="utf-8"))
        if not run["completed"]:
            raise RuntimeError("Incomplete question output: " + str(path))
        expected = expected_conditions
        if diagnostic:
            expected = {("iterative", 16, "raw"), ("iterative", 16, "menu"),
                        ("one_plan", 0, "raw"), ("one_plan", 0, "menu")}
        conditions = {(result["method"], result["budget"], result["variant"]) for result in run["results"]}
        if (run["questions_snapshot"] != [question] or conditions != expected
                or len(run["results"]) != len(expected) or run["diagnostic"] != diagnostic
                or any(result["question_id"] != question["id"] for result in run["results"])):
            raise ValueError("Question output does not match the assigned trials: " + str(path))
        if run["graph_sha256"] != manifest["files"]["data/media-knowledge-graph-expanded.json"] or run["model_digest"] != manifest["model_digest"]:
            raise ValueError("Graph or model fingerprint differs in " + str(path))
        question_runs.append({"path": str(path), "workers": run["parallel_questions"],
                              "hardware": run["cluster_hardware"], "seconds": run["wall_seconds"]})
        failures += count_failures(run)
        for result in run["results"]:
            executed_calls += result["metrics"]["executed_model_calls"]
            executed_input_tokens += result["metrics"]["executed_input_tokens"]
            executed_output_tokens += result["metrics"]["executed_output_tokens"]
        if combined is None:
            combined = run
        else:
            combined["questions_snapshot"].extend(run["questions_snapshot"])
            combined["results"].extend(run["results"])
            if combined["parallel_questions"] != run["parallel_questions"]:
                combined["parallel_questions"] = None
            if combined["cluster_hardware"] != run["cluster_hardware"]:
                combined["cluster_hardware"] = None
    combined["question_runs"] = question_runs
    combined["questions_path"] = questions_source
    combined["stage"] = "diagnostic" if diagnostic else ("calibration" if time_limit is not None else "evaluation")
    combined["wall_seconds"] = seconds if new_questions == len(questions) else None
    combined_path = folder / "combined.json"
    temporary = combined_path.with_suffix(".tmp")
    temporary.write_text(json.dumps(combined, ensure_ascii=False, indent=0), encoding="utf-8")
    temporary.replace(combined_path)
    gpu_memory = None
    reported_context = None
    for loaded in client.ps().models:
        if loaded.size and loaded.size_vram == loaded.size:
            gpu_memory = loaded.size_vram
            reported_context = loaded.context_length
    if gpu_memory is None:
        raise RuntimeError("The model was not entirely on the allocated GPU after the run.")
    return {"questions": len(questions), "new_questions": new_questions, "technical_failures": failures,
            "seconds": seconds, "questions_per_minute": 60 * new_questions / seconds if new_questions else 0,
            "executed_model_calls": executed_calls, "executed_input_tokens": executed_input_tokens,
            "executed_output_tokens": executed_output_tokens, "ollama_reported_vram_bytes": gpu_memory,
            "ollama_reported_context_length": reported_context,
            "output": str(combined_path)}


def save_report():
    temporary = report_path.with_suffix(".tmp")
    temporary.write_text(json.dumps(report, indent=2), encoding="utf-8")
    temporary.replace(report_path)


try:
    start_server(1)
    manifest["ollama_version"] = subprocess.check_output(["ollama", "--version"], text=True).strip()
    for model in client.list().models:
        if model.model == settings["model"]:
            manifest["model_digest"] = model.digest
    if manifest["model_digest"] is None:
        raise SystemExit("The requested model digest was not found.")
    manifest_path = output / "inputs.json"
    if manifest_path.exists():
        if json.loads(manifest_path.read_text(encoding="utf-8")) != manifest:
            raise SystemExit("Inputs or model changed. Keep these results and use a new project folder.")
    else:
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # Keep the fresh development-check questions out of calibration.
    development = json.loads(Path("data/development-iteration.json").read_text(encoding="utf-8"))
    sample = []
    for category in ["1_hop", "2_hop", "3_hop", "4_hop", "branching", "missing_evidence"]:
        for question in development:
            if question["reference"]["category"] == category:
                sample.append(question)
                break
    for question in development:
        if len(sample) == 8:
            break
        if question not in sample:
            sample.append(question)

    report_path = output / "parallelism.json"
    report = {"inputs": manifest, "hardware": hardware, "sample_ids": [q["id"] for q in sample],
              "attempts": {}, "selected_workers": None, "evaluation_attempts": []}
    if report_path.exists():
        saved = json.loads(report_path.read_text(encoding="utf-8"))
        if saved["inputs"] == manifest and saved["hardware"] == hardware:
            report = saved
        else:
            report_path.rename(output / ("parallelism-previous-" + str(time.time_ns()) + ".json"))

    for workers in [1, 2, 4, 8]:
        if str(workers) in report["attempts"]:
            continue
        folder = output / ("calibration-" + str(time.time_ns())) / ("workers-" + str(workers))
        try:
            if workers != 1:
                start_server(workers)
            result = run_questions(sample, folder, workers, "data/development-iteration.json", time_limit=1200)
        except (RuntimeError, TimeoutError, ConnectionError, HTTPError, ResponseError, subprocess.SubprocessError) as error:
            result = {"error": str(error), "output": str(folder)}
        report["attempts"][str(workers)] = result
        save_report()
        print("Parallel comparison:", workers, result, flush=True)

    reliable = []
    for workers in [1, 2, 4, 8]:
        attempt = report["attempts"][str(workers)]
        if "error" not in attempt and attempt["technical_failures"] == 0:
            reliable.append(workers)
    if not reliable:
        raise SystemExit("No reliable parallel setting completed the comparison. Inspect " + str(report_path))
    selected = reliable[0]
    for workers in reliable:
        if report["attempts"][str(workers)]["questions_per_minute"] > report["attempts"][str(selected)]["questions_per_minute"]:
            selected = workers
    report["selected_workers"] = selected
    save_report()
    # If the server stops, keep completed questions and try a smaller calibrated setting.
    evaluation_workers = [selected] + sorted([workers for workers in reliable if workers < selected], reverse=True)
    if source == "data/development-iteration.json":
        diagnostic_sample = []
        for direction in ["in", "out"]:
            matches = [q for q in development if q["reference"]["category"] == "1_hop"
                       and q["reference"]["directions"] == [direction]]
            diagnostic_sample.extend(matches[:2])
        for category in ["2_hop", "3_hop", "4_hop", "branching", "missing_evidence"]:
            matches = [q for q in development if q["reference"]["category"] == category]
            diagnostic_sample.extend(matches[:4])
        report["diagnostic_ids"] = [q["id"] for q in diagnostic_sample]
        save_report()
        for workers in evaluation_workers:
            try:
                start_server(workers)
                result = run_questions(diagnostic_sample, output / "diagnostic", workers, source, diagnostic=True)
            except (RuntimeError, ConnectionError, HTTPError, ResponseError, subprocess.SubprocessError) as error:
                print("Diagnostic interrupted:", error, flush=True)
            else:
                diagnostic_scores = output / "diagnostic" / "scores.json"
                subprocess.run([sys.executable, "score-results.py", result["output"], str(diagnostic_scores)], check=True)
                report["diagnostic"] = dict(result, scores=str(diagnostic_scores), workers=workers)
                save_report()
                break
        else:
            raise SystemExit("Diagnostic interrupted. Completed questions are saved for resubmission.")

    print("Selected", selected, "parallel questions. Starting", source, flush=True)
    questions = json.loads(Path(source).read_text(encoding="utf-8"))
    for workers in evaluation_workers:
        try:
            start_server(workers)
            result = run_questions(questions, output / "evaluation", workers, source)
        except (RuntimeError, ConnectionError, HTTPError, ResponseError, subprocess.SubprocessError) as error:
            report["evaluation_attempts"].append({"workers": workers, "error": str(error)})
            save_report()
            print("Evaluation interrupted:", error, flush=True)
        else:
            attempt = result.copy()
            attempt["workers"] = workers
            report["evaluation_attempts"].append(attempt)
            save_report()
            break
    else:
        raise SystemExit("Evaluation interrupted. Completed questions are saved; inspect the logs before resubmitting.")
    scores_path = output / "evaluation" / "scores.json"
    subprocess.run([sys.executable, "score-results.py", result["output"], str(scores_path)], check=True)
    report["evaluation"] = dict(result, scores=str(scores_path), workers=workers)
    save_report()
    print("Development run:", result, flush=True)
finally:
    stop_server()
