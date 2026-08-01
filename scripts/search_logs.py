import json

log_file = r"C:\Users\lenov\.gemini\antigravity\brain\f7fa4a57-4133-4773-8af8-caba63e9ed0b\.system_generated\logs\transcript.jsonl"

with open(log_file, "r", encoding="utf-8") as f:
    for idx, line in enumerate(f):
        if "639" in line:
            try:
                data = json.loads(line)
                if data.get("step_index") == 639:
                    print("FOUND STEP 639:")
                    # Pretty print the json
                    print(json.dumps(data, indent=2))
            except Exception as e:
                pass
