"""Run with python verify_orders.py in a fresh demo environment with httpx==0.27.0."""
import tempfile,os,secrets
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient

def verify():
    with tempfile.TemporaryDirectory() as folder:
        os.environ.pop('DATABASE_URL',None)
        os.environ['ORDER_FILE']=folder+'/orders.sqlite'
        os.environ['ADMIN_KEY']=secrets.token_hex(24)
        from live import app
        headers={'X-Admin-Key':os.environ['ADMIN_KEY']}
        with TestClient(app,base_url='https://demo') as c, TestClient(app,base_url='https://demo') as other:
            assert c.get('/store').status_code==200
            assert c.get('/manage',headers={'X-Admin-Key':'wrong'}).status_code==403
            p=dict(alias="Demo",city="Pune",item=1,qty=2,payment="UPI")
            assert c.post('/orders',json={**p,'payment':'Cash on Delivery','qty':10}).status_code==422
            oid=c.post('/orders',json=p).json()['id']
            assert oid=='ORD004001'
            assert other.get('/orders/'+oid).status_code==404
            assert c.post('/orders/'+oid,json={'action':'cancel'}).json()['status']=='Cancelled'
            assert c.post('/manage/'+oid,headers=headers,json={'action':'dispatch'}).status_code==409
            with ThreadPoolExecutor(4) as pool:
                ids=list(pool.map(lambda _:c.post('/sample-order',json={}).json()['id'],range(12)))
            assert len(set(ids))==12
            for delay,amount in [(29,0),(30,50),(59,50),(60,100)]:
                oid=c.post('/orders',json=p).json()['id']
                url='/manage/'+oid
                assert c.post(url,headers=headers,json={'action':'dispatch'}).is_success
                assert c.post(url,headers=headers,json={'action':'deliver','minutes':delay+30}).json()['credit']==amount
            assert c.post('/orders/'+oid,json={'action':'issue','note':'Late'}).is_success
            assert c.post(url,headers=headers,json={'action':'resolve','note':'Reviewed'}).is_success
            assert c.post('/orders/'+oid,json={'action':'rate','stars':5}).is_success
            assert c.get('/manage',headers=headers).json()['rating']==5
            for message in (oid,'How much compensation?'):
                assert '₹100' in c.post('/ask',json={'session_id':'demo','message':message}).json()['answer']
            print("All order checks passed")
if __name__=='__main__': verify()
