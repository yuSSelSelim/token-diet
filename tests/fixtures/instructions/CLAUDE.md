---
name: shop
description: "Please note that the deployment target is production."
---

# Please note that this is a shared project

Please note that review comments should be concise.
Please note that review comments should be concise.


- Make sure to run the tests before submitting changes.
- It is important to explain the reason for each change.
- Lütfen sadece gerekli dosyaları değiştir.
- Unutma ki değişiklikler geriye uyumlu olmalı.

## Verification

Run the tests in order to catch regressions.
Read the logs in order to identify the failing step.
You MUST run `pytest -q` before submitting.
NEVER edit /etc/hosts.
ALWAYS use Python 3.11.8.
DO NOT change the command below.

```bash
# Please note that the order matters.
cd ./services/shop
python -m pytest -q
```

Please note that the project uses `pip install -e .` for development.
The documentation lives at https://example.org/shop/v2/setup.
Keep the message "please note that access is denied" intact.

| Condition | Action |
| --- | --- |
| Test failure | Make sure to save the log |
