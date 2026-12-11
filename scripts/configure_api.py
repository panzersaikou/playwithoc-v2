"""Configure the inherited story and graph APIs on the user's own machine."""
import argparse
import getpass
import importlib.util
import os
from pathlib import Path
import shlex
import sys
import tempfile
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PROVIDERS = {
    'aigc': ('AIGC_API_KEY', 'AIGC_API_URL', 'AIGC_MODEL',
             'https://aigc-api.hkust-gz.edu.cn/v1/chat/completions'),
    'deepseek': ('DEEPSEEK_API_KEY', 'DEEPSEEK_API_URL', 'DEEPSEEK_MODEL',
                'https://api.deepseek.com/chat/completions'),
    'compatible': ('LLM_API_KEY', 'LLM_BASE_URL', 'LLM_MODEL', 'https://api.openai.com/v1'),
}


def values_from(path):
    from dotenv import dotenv_values
    return {k: v for k, v in dotenv_values(path).items() if v is not None} if path.is_file() else {}


def validate_url(value):
    p = urlsplit(value)
    if p.username or p.password or p.query or p.fragment or not p.hostname:
        raise ValueError('接口地址应为不含密钥、查询参数或片段的 URL。')
    if p.scheme != 'https' and not (p.scheme == 'http' and p.hostname in {'localhost', '127.0.0.1', '::1'}):
        raise ValueError('远程接口使用 https；本地模型可使用 http://127.0.0.1。')
    return value.rstrip('/')


def save_settings(path, settings):
    """Keep unrelated settings and replace the file atomically with private permissions."""
    from dotenv import set_key
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.env.api-', dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(path.read_text() if path.exists() else '')
        for key, value in settings.items():
            set_key(str(temp), key, str(value))
        temp.chmod(0o600)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def ask(label, default='', required=False):
    suffix = f' [{default}]' if default else ''
    while True:
        value = input(label + suffix + ': ').strip() or default
        if value or not required:
            return value
        print('这一项需要填写。')


def configure(deepseek_pro=False):
    dest = ROOT / 'backend_new/.env'
    values = {**values_from(ROOT / '.env'), **values_from(dest)}
    print('配置故事生成、对话、补图和重写，共用同一个模型服务。密钥只保存到本机 backend_new/.env。')
    old = '' if deepseek_pro else ask('原项目 .env 的路径（可拖入终端；没有则回车）').strip("'\"")
    imported = {}
    if old:
        source = Path(old).expanduser()
        if not source.is_file():
            parts = shlex.split(old)
            if len(parts) == 1:
                source = Path(parts[0]).expanduser()
        if not source.is_file():
            raise ValueError('找不到这个 .env 文件，请检查路径后重试。')
        imported = {k: v for k, v in values_from(source).items()
                    if k.startswith(('LLM_', 'AIGC_', 'DEEPSEEK_'))}
        values.update(imported)
    if not deepseek_pro:
        print('1 = 学校 AIGC；2 = DeepSeek 官方；3 = 其他 OpenAI 兼容接口')
    choices = {'1': 'aigc', '2': 'deepseek', '3': 'compatible'}
    previous = values.get('LLM_PROVIDER', '').lower()
    if previous == 'openai':
        previous = 'compatible'
    default = next((n for n, p in choices.items() if p == previous), '')
    choice = '2' if deepseek_pro else ask('选择服务编号', default, required=True)
    if choice not in choices:
        raise ValueError('请选择 1、2 或 3。')
    provider = choices[choice]
    key_name, url_name, model_name, default_url = PROVIDERS[provider]
    existing = values.get(key_name, '')
    if provider == 'aigc' and not existing:
        existing = values.get('DEEPSEEK_API_KEY', '')  # original AIGC compatibility
    if existing == 'replace_me':
        existing = ''
    key = getpass.getpass('API key（输入不显示' + ('；直接回车沿用已保存的 key' if existing else '') + '）: ').strip() or existing
    if not key or key == 'replace_me':
        raise ValueError('需要实际可用的 API key；没有写入配置。')
    if deepseek_pro:
        url, model = 'https://api.deepseek.com/chat/completions', 'deepseek-v4-pro'
        print('使用 DeepSeek 官方 Pro：' + model + '；接口：' + url)
    else:
        url = validate_url(ask('接口地址（兼容接口填 /v1 根地址；AIGC/DeepSeek 填完整 chat/completions 地址）',
                               values.get(url_name) or default_url, required=True))
        model = ask('你原来能成功调用的模型名称', values.get(model_name, ''), required=True)
    settings = {**imported, 'LLM_PROVIDER': provider, key_name: key, url_name: url,
                model_name: model, 'STORY_DEMO_USE_LLM': '1', 'STORY_ALLOW_FALLBACK': '0'}
    if provider == 'deepseek':
        settings['DEEPSEEK_BASE_URL'] = url.removesuffix('/chat/completions')
        settings['DEEPSEEK_THINKING'] = values.get('DEEPSEEK_THINKING', 'disabled')
        settings['DEEPSEEK_REASONING_EFFORT'] = values.get('DEEPSEEK_REASONING_EFFORT', '')
        settings['DEEPSEEK_RESPONSE_FORMAT'] = values.get('DEEPSEEK_RESPONSE_FORMAT', '0')
    if deepseek_pro:
        settings.update(DEEPSEEK_THINKING='disabled', DEEPSEEK_REASONING_EFFORT='',
                        DEEPSEEK_RESPONSE_FORMAT='1', LLM_TIMEOUT='180', DEEPSEEK_TIMEOUT='180')
        print('Pro 预设采用非思考模式、JSON 输出和 180 秒超时。')
    save_settings(dest, settings)
    overridden = sorted(k for k, v in settings.items() if k in os.environ and os.environ[k] != v)
    if overridden:
        print('终端环境变量会优先于文件；如不是你想用的配置，请先 unset：' + ', '.join(overridden))
    print('配置已保存。没有修改故事目录或 Neo4j 配置。')


def safe_error(error):
    """Describe failures without printing remote bodies, prompts or credentials."""
    text = str(error).lower()
    if 'certificate' in text:
        return 'TLS 证书校验失败：检查 Python 的证书配置和代理；请勿关闭证书校验。'
    if 'ssl' in text or 'tls' in text:
        return 'HTTPS/TLS 连接异常中断；请运行 .venv/bin/python scripts/diagnose_deepseek.py 对比默认连接与直连。'
    if '401' in text or '403' in text:
        return '认证或权限失败：检查 key、服务选择和模型权限。'
    if '404' in text or 'model' in text and 'not found' in text:
        return '接口或模型不存在：检查 URL 和模型名称。'
    if '429' in text or 'rate limit' in text:
        return '服务限流或额度不足，请检查服务账户。'
    if 'timeout' in text or 'timed out' in text or 'connect' in text or 'urlopen' in text:
        return '连接失败或超时：检查网络和 API 地址；学校接口还需确认网络访问条件。'
    return '请求未通过。检查服务配置；错误类型：' + type(error).__name__


def check_connection():
    from dotenv import load_dotenv
    from storygraph.llm import Model
    load_dotenv(ROOT / 'backend_new/.env')
    load_dotenv(ROOT / '.env')
    model = Model()
    if not model.configured:
        print('缺少实际 key 或模型名称。请先运行本脚本完成配置。')
        return False
    spec = importlib.util.spec_from_file_location('api_setup_client', ROOT / 'backend_new/gpt_client/llm_client.py')
    client = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(client)
    print('现在分别检查原故事和图模块的真实 API：发送两个简短 JSON 请求，不发送你的故事。')
    system = 'Return exactly one JSON object: {"ok": true}. No explanation.'
    for label, call in (
        ('原故事生成 API', lambda: client.call_single_json(system, 'Connection test.', max_tokens=256)),
        ('图生成 / 补图 / 重写 API', lambda: model.call(system, {'action': 'connection_test'})),
    ):
        try:
            result = call()
            if not isinstance(result, dict) or result.get('ok') is not True:
                print(label + '：模型没有返回要求的 JSON；请检查该模型是否支持结构化输出。')
                return False
        except Exception as exc:
            print(label + '：' + safe_error(exc))
            return False
        print(label + '：连接成功。')
    print('两个 API 均已连通。重启后端使新配置生效，再生成故事。')
    return True


def main():
    parser = argparse.ArgumentParser(description='Configure and test real story/graph model APIs locally')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='Check saved configuration without editing it')
    mode.add_argument('--deepseek-pro', action='store_true', help='Set official DeepSeek Pro URL/model automatically; ask only for the key')
    parser.add_argument('--skip-check', action='store_true', help='Save configuration without calling the API')
    args = parser.parse_args()
    try:
        if not args.check:
            configure(deepseek_pro=args.deepseek_pro)
        return 0 if args.skip_check or check_connection() else 1
    except (EOFError, KeyboardInterrupt):
        print('\n配置已取消。')
        return 1
    except ValueError as exc:
        print(str(exc))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
