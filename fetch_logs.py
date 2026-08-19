import urllib.request, json
try:
    req = urllib.request.Request('https://api.github.com/repos/jituchoudhary367/ML-Orchestrator/actions/runs')
    with urllib.request.urlopen(req) as response:
        data = json.loads(response.read().decode())
        if 'workflow_runs' in data:
            run = data['workflow_runs'][0]
            run_id = run['id']
            print(f"Latest run ID: {run_id}, head_commit: {run['head_commit']['message'][:50]}, status: {run['conclusion']}")
            
            # Get jobs for the run
            req_jobs = urllib.request.Request(f'https://api.github.com/repos/jituchoudhary367/ML-Orchestrator/actions/runs/{run_id}/jobs')
            with urllib.request.urlopen(req_jobs) as rj:
                jobs_data = json.loads(rj.read().decode())
                if 'jobs' in jobs_data:
                    for job in jobs_data['jobs']:
                        print(f"Job: {job['name']} - Status: {job['conclusion']}")
                        if job['conclusion'] == 'failure':
                            job_id = job['id']
                            print(f"Fetching logs for failed job {job_id}...")
                            req_logs = urllib.request.Request(f'https://api.github.com/repos/jituchoudhary367/ML-Orchestrator/actions/jobs/{job_id}/logs')
                            try:
                                with urllib.request.urlopen(req_logs) as rl:
                                    logs = rl.read().decode()
                                    lines = logs.splitlines()
                                    # print the last 150 lines
                                    print("\\n".join(lines[-150:]))
                            except Exception as e:
                                print("Could not fetch logs directly, it might be a redirect or need auth:", e)
except Exception as e:
    print('Error:', e)
