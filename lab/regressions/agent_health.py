"""Local configuration check only. The startup check never invokes paid APIs."""
import os
provider=os.getenv('AI_PROVIDER','deepseek')
keys={'openai':'OPENAI_API_KEY','deepseek':'DEEPSEEK_API_KEY','qwen':'DASHSCOPE_API_KEY'}
model=os.getenv('AI_MODEL') or {'openai':'gpt-6.3-astra','deepseek':'deepseek-v4-pro'}.get(provider,'')
ready=provider in keys and bool(os.getenv(keys[provider],'').strip()) and bool(model)
from pathlib import Path
if provider in keys and model and not ready:
    secret=Path(os.getenv('CAMPUS_SECRET_DIR',Path.home()/'.zhixing-campus'))/('key-'+provider)
    ready=secret.is_file() and not secret.is_symlink() and 0<secret.stat().st_size<=2048
if provider=='qwen':ready=ready and bool(os.getenv('DASHSCOPE_WORKSPACE'))
print('Cloud config present; inference not tested.' if ready else 'Cloud settings missing. Campus tools available. No local model started.')
raise SystemExit(0 if ready else 2)
