import sys,os,tempfile,types,secrets
from fastapi.testclient import TestClient
with tempfile.TemporaryDirectory() as tmp:
 os.environ.pop('DATABASE_URL',None)
 os.environ['ORDER_FILE']=tmp+'/test.sqlite'
 for name in ['predict','agent','memory','text','live_text']:
    mod=types.ModuleType(name)
    mod.RISK_THRESHOLD=.2
    mod.Memory=mod.load_model=mod.predict_one=mod.classify_ticket=mod.run_agent=None
    sys.modules['src.'+name if name!='live_text' else name]=mod
 from live import app
 with TestClient(app,base_url='https://testserver') as a,TestClient(app,base_url='https://testserver') as b:
    assert 'Welcome back' in a.get('/').text
    for url in ['/store','/manage','/db-status','/docs','/orders/ORD004001']:
        assert a.get(url).status_code==401
    assert a.post('/ask',json={}).status_code==401
    body=dict(email='abc@example.com',password=secrets.token_hex(16))
    assert a.post('/auth/signup',json=body).is_success
    assert 'Place demo order' in a.get('/').text
    oid=a.post('/sample-order',json={}).json()['id']
    assert b.post('/auth/signup',json={**body,'email':'two@example.com'}).is_success
    assert b.get('/orders/'+oid).status_code==404
    assert a.post('/auth/logout',json={}).is_success
    assert a.get('/store').status_code==401
    assert a.post('/auth/login',json={**body,'password':'incorrect123456'}).status_code==401
    assert a.post('/auth/login',json=body).is_success
    assert a.get('/orders/'+oid).is_success
    print('Login tests passed')
