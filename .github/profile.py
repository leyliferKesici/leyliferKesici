"""Generate two self-contained SVGs using the GitHub Actions token."""
from collections import Counter
from html import escape
import json, os, pathlib, urllib.request

def query(body, **variables):
    req = urllib.request.Request('https://api.github.com/graphql',
        data=json.dumps(dict(query=body, variables=variables)).encode(),
        headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'], 'User-Agent':'profile-art'})
    with urllib.request.urlopen(req,timeout=40) as response:
        result=json.load(response)
    if result.get('errors'):
        raise RuntimeError(result['errors'][0]['message'])
    return result['data']['user']

def collect(login):
    weeks=query('''query($login:String!){user(login:$login){
      contributionsCollection{contributionCalendar{weeks{contributionDays{weekday contributionCount}}}}
    }}''',login=login)['contributionsCollection']['contributionCalendar']['weeks']
    stats=[0,0,0]
    langs=Counter()
    cursor=None
    while True:
        page=query('''query($login:String!,$cursor:String){user(login:$login){
          repositories(first:30,after:$cursor,privacy:PUBLIC,ownerAffiliations:[OWNER],isFork:false){
            nodes{stargazerCount forkCount languages(first:100,orderBy:{field:SIZE,direction:DESC}){
              edges{size node{name}}}}
            pageInfo{hasNextPage endCursor}
          }}}''',login=login,cursor=cursor)['repositories']
        for repo in page['nodes']:
            stats[0]+=1
            stats[1]+=repo['stargazerCount']
            stats[2]+=repo['forkCount']
            for edge in repo['languages']['edges']:
                langs[edge['node']['name']]+=edge['size']
        if not page['pageInfo']['hasNextPage']: break
        cursor=page['pageInfo']['endCursor']
    return weeks,stats,langs

def svg(w,h,title,body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}"><title>{title}</title>{body}</svg>'

def cards(stats,langs):
    def label(x,y,t,color='#ede9fe',size=16):
        return f'<text x="{x}" y="{y}" fill="{color}" font-family="Verdana,sans-serif" font-size="{size}">{escape(str(t))}</text>'
    out=''
    for x,title,subtitle in [(0,'Public projects','Owned repositories · forks excluded'),(364,'Top languages','Code bytes · default branches')]:
        out+=f'<rect x="{x+1}" y="1" width="354" height="186" rx="14" fill="#17152b" stroke="#514572"/>'
        out+=label(x+18,32,title,'#d7bcff',20)+label(x+18,55,subtitle,'#bdb6d6',13)
    for i,(name,count) in enumerate(zip(['Repositories','Stars received','Forks received'],stats)):
        out+=label(18,90+i*36,name)+label(272,90+i*36,count,'#82ead3')
    total=sum(langs.values())
    if not total: out+=label(382,108,'No public language data yet.')
    for i,(name,count) in enumerate(langs.most_common(4)):
        pct=count/total
        y=86+i*27
        out+=label(382,y,name[:15],size=14)+label(643,y,f'{pct:.1%}',size=14)
        out+=f'<rect x="525" y="{y-10}" width="106" height="8" rx="4" fill="#38304f"/><rect x="525" y="{y-10}" width="{106*pct:.2f}" height="8" rx="4" fill="#c6a5ff"/>'
    return svg(720,188,'Public GitHub projects and languages',out)

def snake(weeks):
    cells={(x,d['weekday']):d['contributionCount'] for x,w in enumerate(weeks) for d in w['contributionDays']}
    assert cells
    width=len(weeks)*14+12
    route=[(0,3)]
    targets={p for p,v in cells.items() if v}
    # Move to the next active day, one square at a time.
    for x in range(len(weeks)):
        ys=sorted(y for a,y in targets if a==x)
        if ys and abs(ys[-1]-route[-1][1])<abs(ys[0]-route[-1][1]): ys.reverse()
        for y in ys or [route[-1][1]]:
            a,b=route[-1]
            if a<x: route.append((x,b))
            while b!=y:
                b+=1 if b<y else -1
                route.append((x,b))
    n=len(route)+12
    secs=max(9,n*.105)
    out='<rect width="100%" height="100%" rx="10" fill="#17152b"/>'
    for (x,y),v in cells.items():
        color=['#302849','#665193','#926bc7','#bf92ef','#ebceff'][sum(v>=a for a in [1,3,6,10])]
        out+=f'<rect x="{8+x*14}" y="{8+y*14}" width="10" height="10" rx="2" fill="{color}">'
        if v:
            at=(route.index((x,y))+1)/n
            out+=f'<animate attributeName="fill" values="{color};#302849;{color}" keyTimes="0;{at:.5f};0.99" calcMode="discrete" dur="{secs}s" repeatCount="indefinite"/>'
        out+='</rect>'
    path='M '+' L '.join(f'{13+x*14} {13+y*14}' for x,y in [(-1,3)]+route+[(len(weeks)+11,route[-1][1])])
    for i in reversed(range(7)):
        color=['#e6ccff','#d7adff','#c38afa','#ae72ee','#9d60d7','#8852bf','#7848ab'][i]
        out+=f'<g><rect x="-6" y="-6" width="12" height="12" rx="4" fill="{color}"/>'
        if i==0: out+='<circle cx="2" cy="-2.5" r="1.5"/><circle cx="2" cy="2.5" r="1.5"/>'
        out+=f'<animateMotion path="{path}" rotate="auto" begin="{-secs+i*secs/n}s" dur="{secs}s" repeatCount="indefinite"/></g>'
    return svg(width,110,'Contribution activity over the last year',out)

if __name__=='__main__':
    weeks,stats,langs=collect(os.environ['GITHUB_REPOSITORY_OWNER'])
    dest=pathlib.Path('rendered')
    dest.mkdir(exist_ok=True)
    for name,data in [('stats',cards(stats,langs)),('snake',snake(weeks))]:
        (dest/(name+'.svg')).write_text(data,encoding='utf-8')
