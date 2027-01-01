const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const script=name=>fs.readFileSync('desktop/ui/'+name+'.js','utf8');
const keyword='航天 + 科技',q=encodeURIComponent(keyword);
const addresses={
  baidu:'https://www.baidu.com/s?tn=news&word='+q,
  toutiao:'https://so.toutiao.com/search?keyword='+q+'&pd=information&dvpf=pc'
};
const baidu='https://baijiahao.baidu.com/s?id=';
const toutiao='https://www.toutiao.com/article/';
const jump=url=>'https://sou.toutiao.com/search/jump?url='+encodeURIComponent(url)+'&aid=1';

// Exercise the exact script injected into an isolated platform page, with no reader bridge.
function page(site,links=[],text='',address=addresses[site]){
  const document={title:'',body:{innerText:text},readyState:'complete',querySelector:()=>null,
    querySelectorAll(selector){
      assert.ok(selector.includes(site==='baidu'?'h3 a[href]':'.cs-header a[href]'));
      return links.map(({href,mu,land,title='航天  新闻',detail=' 摘要\n内容 '})=>({
        href,textContent:title,getAttribute:key=>key==='data-landurl'?land:null,
        closest:()=>({getAttribute:key=>key==='mu'?mu:null,querySelector:()=>({textContent:detail})})
      }));
    }};
  const run=vm.runInNewContext(script('search-page'),{location:new URL(address),document,URL,URLSearchParams});
  return JSON.parse(JSON.stringify(run(site)));
}

test('Baidu resolves only direct Baijiahao IDs from headlines and result attributes',()=>{
  const redirect='https://www.baidu.com/link?url=opaque';
  const result=page('baidu',[
    {href:redirect,mu:baidu+'123&source=extra'},{href:baidu+'123#repeat'},
    {href:redirect,land:baidu+'456'},{href:baidu+'789'},
    {href:redirect},{href:baidu+'1&id=2'},{href:baidu+'bad'},{href:baidu+'1'.repeat(21)},
    {href:'https://baijiahao.baidu.com.invalid/s?id=1'},{href:'http://baijiahao.baidu.com/s?id=1'}
  ]);
  assert.equal(result.query,keyword);
  assert.deepEqual(result.items.map(i=>i.url),['123','456','789'].map(id=>baidu+id));
  assert.equal(result.items[0].title,'航天 新闻');
  assert.equal(result.items[0].detail,'摘要 内容');
});

test('Toutiao extracts article IDs from PC headline wrappers without following redirects',()=>{
  const result=page('toutiao',[
    {href:jump(jump('http://www.toutiao.com/a123/'))},
    {href:'https://so.toutiao.com/search/jump?url='+encodeURIComponent('https://toutiao.com/group/456/')},
    {href:toutiao+'789/?from=search#fragment'},{href:toutiao+'123'},
    {href:'https://other.example/search/jump?url='+encodeURIComponent(toutiao+'1')},
    {href:jump('https://www.toutiao.com.invalid/article/2/')},{href:jump(jump(jump(toutiao+'3')))},
    {href:jump('https://www.toutiao.com/trending/4/')},{href:jump(toutiao+'5')+'&url='+toutiao+'6'},
    {href:'http://www.toutiao.com/a7/'},{href:'https://www.toutiao.com:8443/article/8/'}
  ]);
  assert.equal(result.query,keyword);
  assert.deepEqual(result.items.map(i=>i.url),['123','456','789'].map(id=>toutiao+id));
  assert.equal(page('toutiao',Array.from({length:12},(_,i)=>({href:toutiao+i}))).items.length,10);
});

test('Platform pages distinguish challenges, empty results, untrusted links and pending navigation',()=>{
  assert.equal(page('baidu',[],'','https://wappass.baidu.com/static/captcha/page').status,'verify');
  assert.equal(page('toutiao',[{href:toutiao+'1'}],'请完成验证').status,'verify');
  assert.equal(page('baidu',[],'请先登录').status,'login');
  assert.equal(page('toutiao',[],'访问过于频繁').status,'restricted');
  assert.equal(page('baidu',[],'抱歉，没有找到与“航天”相关的资讯').status,'empty');
  assert.equal(page('toutiao',[],'暂无相关结果').status,'empty');
  assert.equal(page('baidu',[{href:'https://www.baidu.com/link?url=opaque'}]).status,'unsupported');
  assert.equal(page('baidu',[{href:baidu+'123'}],'','https://www.baidu.com/s?wd=other').status,'wait');
  assert.equal(page('toutiao',[{href:toutiao+'123'}],'',jump(toutiao+'123')).status,'wait');
});

function reader(follows,respond,web=false){
  const window={},calls=[],modal={innerHTML:''},fields={'#modal':modal,'.scroll':{},'#category':{focus(){},value:''}};
  const env=vm.createContext({window,URL,document:{querySelector:key=>fields[key]}});
  for(const file of ['library','reader'])vm.runInContext(script(file),env);
  const state={items:[],prefs:{sources:[]},health:{},page:'overview'};
  const ui=window.newsReader({state,web,esc:String,icon:()=>'',badge:()=>'',brands:window.newsDomestic,healthLabels:{},
    draw(){},notify(){},api:async(action,data)=>{
      if(action==='readerSave')return;
      calls.push([action,data.site,data.keyword]);
      return respond(action,data);
    }});
  ui.init({version:1,follows});
  return {ui,calls,modal,fields,click:(reader,value='')=>ui.click({dataset:{reader,value}})};
}
const settle=()=>new Promise(resolve=>setImmediate(resolve));

test('Editing leaves new sites off until selected and browser previews remain local',async()=>{
  const follows=[{keyword,sites:['weibo']},{keyword:'静音',sites:['toutiao'],muted:true}];
  const r=reader(follows,()=>({status:'empty'}));
  await r.ui.lookup(keyword);
  assert.match(r.modal.innerHTML,/启动应用.*取消静音.*仅向勾选的平台发送关键词/);
  assert.match(r.modal.innerHTML,/data-search-site="weibo" checked/);
  for(const site of ['baidu','toutiao']){
    assert.ok(r.modal.innerHTML.includes('data-search-site="'+site+'"'));
    assert.ok(!r.modal.innerHTML.includes('data-search-site="'+site+'" checked'));
  }
  r.fields['[data-search-site="baidu"]']={checked:true};
  await r.click('add');
  await settle();
  assert.deepEqual(r.calls,[['searchNews','baidu',keyword]]);
  const web=reader([{keyword,sites:['baidu','toutiao']}],()=>{},true);
  web.ui.search();
  await web.ui.lookup(keyword);
  assert.doesNotMatch(web.modal.innerHTML,/data-search-site/);
  assert.deepEqual(web.calls,[]);
});

test('Only the blocked site opens and retries. The reader revalidates article URLs at the bridge',async()=>{
  let verified=false;
  const r=reader([{keyword,sites:['baidu','toutiao']}],(action,{site})=>{
    if(action==='openSearch'){verified=true;return {status:'retry'};}
    if(site==='toutiao')return {status:'empty'};
    if(!verified)return {status:'verify'};
    return {status:'ok',query:keyword,items:[
      {url:baidu+'123&from=tracking',title:keyword+' 报道'},
      {url:baidu+'456&id=123',title:keyword+' 重复编号'},
      {url:toutiao+'789',title:keyword+' 错误平台'}
    ]};
  });
  r.ui.search();
  await settle();
  assert.match(r.ui.following(),/百度<small>需验证/);
  assert.match(r.ui.following(),/今日头条<small>暂无结果/);
  await r.click('openSite','baidu');
  await settle();
  assert.deepEqual(r.calls.slice(0,2).sort(),[['searchNews','baidu',keyword],['searchNews','toutiao',keyword]]);
  assert.deepEqual(r.calls.slice(2),[['openSearch','baidu',keyword],['searchNews','baidu',keyword]]);
  const html=r.ui.following();
  assert.match(html,/报道/);
  assert.doesNotMatch(html,/重复编号|错误平台/);
  await r.click('event',html.match(/data-reader="event" data-value="([^"]+)"/)[1]);
  assert.ok(r.modal.innerHTML.includes(baidu+'123"'));
  assert.doesNotMatch(r.modal.innerHTML,/tracking/);
});
