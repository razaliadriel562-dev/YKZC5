import urllib.request
import urllib.parse
import json

api_key = '5U3ysp72iF62D2xSeb9mPBxy'
secret_key = 'WaMRYVestIqLtwgD6NYGTMHU7B2XKXfM'

auth_url = 'https://aip.baidubce.com/oauth/2.0/token?' + urllib.parse.urlencode({
    'grant_type': 'client_credentials',
    'client_id': api_key,
    'client_secret': secret_key
})

print('正在测试百度 API...')
print('URL:', auth_url[:50] + '...')

try:
    with urllib.request.urlopen(auth_url, timeout=10) as response:
        result = json.loads(response.read().decode('utf-8'))
        print('结果:', result)
        if 'access_token' in result:
            print('✓ API 配置成功！access_token:', result['access_token'][:20] + '...')
        else:
            print('✗ 获取 access_token 失败:', result)
except Exception as e:
    print('✗ 请求失败:', e)
