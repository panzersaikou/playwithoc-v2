"""No-key HTTPS probes using the same Python/urllib runtime as story generation."""
import platform
import ssl
import urllib.error
import urllib.request

URL = 'https://api.deepseek.com/models'


def probe(open_url):
    # No .env, Authorization, model generation or story data is involved.
    request = urllib.request.Request(URL, method='GET')
    try:
        with open_url(request, timeout=15) as response:
            return f'HTTP {response.status}'
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        return f'HTTP {code}'
    except (urllib.error.URLError, OSError) as exc:
        reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
        detail = str(reason).lower()
        if isinstance(reason, ssl.SSLCertVerificationError) or 'certificate_verify_failed' in detail:
            return 'TLS certificate verification failed'
        if isinstance(reason, ssl.SSLEOFError) or 'unexpected_eof' in detail:
            return 'SSL EOF: TLS connection closed unexpectedly'
        if isinstance(reason, ssl.SSLError):
            return 'TLS connection failed'
        if isinstance(reason, TimeoutError) or 'timed out' in detail:
            return 'Connection timed out'
        # Do not print raw exceptions: they may contain a proxy URL/password.
        return 'Connection failed (' + type(reason).__name__ + ')'


def main():
    print('Python:', platform.python_version(), '|', ssl.OPENSSL_VERSION, flush=True)
    proxies = urllib.request.getproxies()
    print('urllib 检测到 HTTPS 代理配置:', bool(proxies.get('https')), flush=True)
    print('无 key 检查：HTTP 401 是预期结果，表示收到 HTTP 响应；不验证你的 key。', flush=True)
    default = probe(urllib.request.urlopen)
    print('Python 默认连接:', default, flush=True)
    # Only this probe bypasses urllib proxies; certificate verification stays on.
    direct = probe(urllib.request.build_opener(urllib.request.ProxyHandler({})).open)
    print('Python 直连:', direct, flush=True)
    if default != 'HTTP 401' and direct == 'HTTP 401':
        print('直连收到预期响应。可临时仅让 DeepSeek 绕过 HTTP 代理，检查真实 API：')
        print('NO_PROXY=api.deepseek.com no_proxy=api.deepseek.com .venv/bin/python scripts/configure_api.py --check')
    elif default == 'HTTP 401':
        print('默认 Python HTTPS 已收到预期响应。继续检查保存的 key、模型与 JSON 请求：')
        print('.venv/bin/python scripts/configure_api.py --check')
    else:
        print('请提供以上输出及 curl 检查结果，以继续定位；这些输出不包含 key。')
    print('本检查不修改配置，不影响 Neo4j/SSH；直连不保证绕过 VPN/TUN 路由。')
    return 0 if default == 'HTTP 401' or direct == 'HTTP 401' else 1


if __name__ == '__main__':
    raise SystemExit(main())
