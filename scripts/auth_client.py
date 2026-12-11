import json,pathlib,urllib.request
class Sessions:
    def __init__(self,url):
        self.url=url.rstrip('/');self.tokens={};self.passwords=json.loads((pathlib.Path(__file__).resolve().parents[1]/'.auth/passwords.json').read_text())
    def token(self,actor):
        if actor not in self.passwords:return 'invalid'
        if actor not in self.tokens:
            req=urllib.request.Request(self.url+'/api/identity/login',data=json.dumps({'username':actor,'password':self.passwords[actor]}).encode(),headers={'Content-Type':'application/json'})
            with urllib.request.urlopen(req,timeout=20) as r:self.tokens[actor]=json.load(r)['token']
        return self.tokens[actor]
