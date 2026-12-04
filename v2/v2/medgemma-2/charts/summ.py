import json,sys,base64
def summ(path):
    d=json.load(open(path)); q=d[1]['content']; steps=[]; ans=None
    pend={}
    for m in d[2:]:
        if m['role']=='assistant':
            if m.get('tool_calls'):
                for tc in m['tool_calls']:
                    a=json.loads(tc['function']['arguments']); pend[tc['id']]=(tc['function']['name'],a)
            else: ans=m.get('content')
        elif m['role']=='tool':
            name,a=pend.get(m['tool_call_id'],('?',{}))
            try: b=json.loads(m['content'])
            except: b={}
            if b.get('resourceType')=='Bundle':
                n=len(b.get('entry',[])); nxt=any(l['relation']=='next' for l in b.get('link',[]))
                res=f"{n} resources"+(" , next link" if nxt else "")
            elif b.get('resourceType')=='OperationOutcome':
                res="error: "+b['issue'][0].get('diagnostics','')
            else: res=b.get('resourceType','?')
            steps.append((name,a,res))
    return q,steps,ans
if __name__=='__main__':
    for p in sys.argv[1:]:
        q,s,a=summ(p); print('##',p,q); [print('  ',x) for x in s]; print('  ANSWER',repr(a))
