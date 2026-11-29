# Job application tracker
Demo: https://youtu.be/TYtCPTlnQrc

### Fetch from Gmail via Google OAuth Client ID
<img width="1820" height="896" alt="image" src="https://github.com/user-attachments/assets/81564160-4a51-4188-934f-d737fd0e0033" />

### Check in Homepage on total listed interview schedule
<img width="1912" height="901" alt="image" src="https://github.com/user-attachments/assets/86e58a5d-d4eb-46f0-a1a4-1b1a0b0d3acf" />


A local job application tracker with three tabs:

- **Home** shows applications grouped by month and lets you search by company, role, status, or date.
- **Pipeline** lists applications, lets you update their status, and provides an edit action.
- **Settings** lets you add or edit an application manually, import applications from JSON, or sync matching messages from Gmail.

Application records and the Gmail sync checkpoint are stored in `data/applications.json`. The directory is created when the server starts.

Manual creates and edits are validated by the server and written to the JSON file. Edit an application from the Pipeline tab to update its company, role, status, or date.

Settings can import a JSON array of application records or an object containing an `applications` array. Each record must include `company`, `role`, `status` (`Applied`, `Interviewing`, `Rejected`, or `Review`), and a `date` in `YYYY-MM-DD` format. Import replaces all current application records, preserves the Gmail sync checkpoint, and refreshes Home and Pipeline. Files are limited to 2 MB and 500 applications.

## Run locally

```sh
npm install
npm start
```

Open [http://127.0.0.1:3000](http://127.0.0.1:3000). Set `DATA_DIR` to change the directory used for the JSON file.

## Configure Ollama for Gmail classification

The local classifier sends email content to Ollama's chat API. Install and start Ollama, then download the model you want to use. For example:

```sh
ollama pull llama3.2:3b
```

The classifier needs Ollama reachable at its HTTP API address and the selected model available locally. Check installed models with `ollama list`.

### Running the classifier directly

In another terminal, install the classifier dependencies in the Python environment you use for this project, then start FastAPI:

```sh
python3 -m pip install -r python/requirements.txt
python3 -m uvicorn app:app --app-dir python --host 127.0.0.1 --port 8000
```

A virtual environment is optional. Configure the classifier with these environment variables before starting Uvicorn:

| Variable | Default when running directly | Description |
| --- | --- | --- |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama server base URL. Do not include `/api/chat`; the classifier appends that path. |
| `OLLAMA_MODEL` | `llama3.2:3b` | Installed Ollama model tag used for classification. |
| `CLASSIFIER_REVIEW_THRESHOLD` | `0.5` | Confidence below which a job-related email is assigned `Review`. Must be between `0` and `1`. |

For example, on Linux or macOS:

```sh
export OLLAMA_BASE_URL=http://127.0.0.1:11434
export OLLAMA_MODEL=llama3.2:3b
export CLASSIFIER_REVIEW_THRESHOLD=0.85
python3 -m uvicorn app:app --app-dir python --host 127.0.0.1 --port 8000
```

In PowerShell, set the same values with `$env:OLLAMA_BASE_URL`, `$env:OLLAMA_MODEL`, and `$env:CLASSIFIER_REVIEW_THRESHOLD` before running Uvicorn.

The classifier uses Ollama's `/api/chat` endpoint with streaming disabled and structured JSON output. Temperature is fixed at `0`, and each request has a 10-minute timeout; these are not environment-configurable.

To enable Gmail sync, enter a Google OAuth Web application client ID in Settings and allow the page's origin. The app requests read-only Gmail access; its access token stays in the browser tab's memory. A successful sync saves a checkpoint in `applications.json`. Each sync searches Gmail's Updates category after the later of that checkpoint and 30 days ago. This lets a recent checkpoint drive incremental sync while limiting recovery after an older checkpoint to the last 30 days. Messages are sorted oldest-first and sent to the local classifier in batches of up to 20. The classifier requests within each batch run concurrently, but batches are processed sequentially; there is no configurable worker-pool setting. Already-tracked messages are deduplicated, unrelated messages are ignored, and related messages update the application for that company and role. Sync never modifies or deletes email.

## Run with Docker Compose

```sh
docker compose up -d --build
```

The app is available at [http://127.0.0.1:3000](http://127.0.0.1:3000). Compose stores `applications.json` in the persistent `application_data` volume and runs the classifier service. Set `OLLAMA_BASE_URL` to an address the classifier container can use to reach Ollama on the host.

Compose reads `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, and `CLASSIFIER_REVIEW_THRESHOLD` from the `.env` file beside `docker-compose.yml`, or uses these defaults:

| Variable | Compose default |
| --- | --- |
| `OLLAMA_BASE_URL` | `http://host.docker.internal:11434` |
| `OLLAMA_MODEL` | `llama3.2:1b` |
| `CLASSIFIER_REVIEW_THRESHOLD` | `0.85` |

Pull the configured model on the machine running Ollama (for example, `ollama pull llama3.2:1b`). The Compose URL must be reachable from inside the classifier container. On Linux, if `host.docker.internal` does not resolve in your Docker setup, set `OLLAMA_BASE_URL` in `.env` to an Ollama address reachable from the container. Restart/recreate the services after changing these values.

<img width="1462" height="481" alt="image" src="https://github.com/user-attachments/assets/4f4551ff-7dc3-4f78-b8b1-1f64859defa6" />

``` docker compose logs -f app classifier ```

<img width="992" height="190" alt="image" src="https://github.com/user-attachments/assets/d81a8cb4-9073-4868-8cff-55e6122cec4b" />
<img width="1091" height="165" alt="image" src="https://github.com/user-attachments/assets/db50a5fb-914c-418f-8c48-20c10a54f525" />
<img width="1092" height="210" alt="image" src="https://github.com/user-attachments/assets/ac01aea0-39d8-4f76-907f-5755914541a8" />
<img width="1121" height="167" alt="image" src="https://github.com/user-attachments/assets/02ec8266-1fb2-4739-972e-23335682aa95" />


Existing records in a previous MongoDB instance are not imported automatically. Export or copy them into the JSON store before removing any old database or volume.
