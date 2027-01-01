let manuals, manualRequest, selectedGuide='readme';
const GUIDE_GROUPS=[
 {id:'getting-started',label:'Getting Started',ids:['readme','docs-readme','docs-quick_start','docs-desktop','docs-installation_and_updates','docs-configuration_files']},
 {id:'remote-streaming',label:'Remote & Streaming',ids:['docs-remote','docs-remote_streaming','docs-remote_app','docs-remote_input']},
 {id:'displays',label:'Displays',ids:['docs-displays_and_audio']},
 {id:'devices',label:'Devices & Wake',ids:['docs-devices']},
 {id:'actions',label:'Actions',ids:['docs-automation','docs-steam','docs-custom_actions','docs-action_aliases']},
 {id:'shortcuts',label:'Shortcuts',ids:['docs-shortcuts','docs-decky_loader','docs-GAMEMODE']},
 {id:'maintenance-reference',label:'Maintenance & Reference',ids:['docs-maintenance','docs-dependencies','docs-android_ssh','docs-ios_ssh','changelog']},
];
async function loadGuides(guide,anchor=''){
 const topic=guide||selectedGuide;
 selectedGuide=topic;
 if(!manuals){
  manualRequest??=api('/api/manager/guides').then(result=>{manuals=result.guides||{};})
   .finally(()=>{manualRequest=null;});
  await manualRequest;
 }
 if(currentTab==='guides'&&selectedGuide===topic)showGuide(topic,anchor,Boolean(guide));
}
function appendHighlighted(parent,text,query){
 const lower=text.toLowerCase();let position=0;
 while(query){
  const index=lower.indexOf(query,position);
  if(index<0)break;
  if(index>position)parent.append(document.createTextNode(text.slice(position,index)));
  const mark=document.createElement('mark');mark.textContent=text.slice(index,index+query.length);parent.append(mark);
  position=index+query.length;
 }
 if(position<text.length)parent.append(document.createTextNode(text.slice(position)));
}
function guideMatches(guide,query){
 if(!query)return true;
 return guide.title.toLowerCase().includes(query)||
  (guide.headings||[]).some(heading=>heading.title.toLowerCase().includes(query))||
  (guide.search||'').toLowerCase().includes(query);
}
function guideSnippet(guide,query){
 const heading=(guide.headings||[]).find(item=>item.title.toLowerCase().includes(query));
 if(heading)return 'Section: '+heading.title;
 const text=guide.search||'';
 const index=text.toLowerCase().indexOf(query);
 if(index<0)return '';
 return text.slice(Math.max(0,index-28),index+query.length+45).replace(/\s+/g,' ').trim();
}
function enhanceGuideArticle(id,article){
 const guide=manuals[id];if(!guide)return;
 const headings=Array.isArray(guide.headings)?guide.headings:[];
 if(headings.length<3)return;
 const toc=document.createElement('details');toc.className='guide-toc';toc.id='guideToc';toc.dataset.detailsKey='guide-toc:'+id;toc.dataset.defaultOpen='0';
 const label=document.createElement('summary');label.textContent='In this guide';toc.append(label);
 const list=document.createElement('ul');
 for(const heading of headings){
  const target=document.getElementById('guide-'+heading.anchor);
  if(!target)continue;
  const item=document.createElement('li');
  const link=document.createElement('a');link.href='#guide-'+heading.anchor;
  link.dataset.tocAnchor=heading.anchor;link.className='toc-depth-'+heading.depth;link.textContent=heading.title;
  item.append(link);list.append(item);
 }
 if(!list.children.length)return;
 label.textContent='In this guide · '+list.children.length+' sections';
 toc.append(list);
 const title=article.querySelector('h2');
 if(title)title.after(toc);else article.prepend(toc);
}
function markGuideTopic(article,anchor){
 for(const link of article.querySelectorAll('[data-toc-anchor]')){
  if(link.dataset.tocAnchor===anchor)link.setAttribute('aria-current','location');
  else link.removeAttribute('aria-current');
 }
 article.querySelector('.current-topic')?.classList.remove('current-topic');
 if(anchor)document.getElementById('guide-'+anchor)?.classList.add('current-topic');
}
function showGuide(id,anchor='',reveal=false){
 if(!manuals?.[id])return;
 selectedGuide=id;
 const article=$('guideContent');
 if(article.dataset.guide!==id){
  article.dataset.guide=id;
  article.innerHTML=manuals[id].html;
  enhanceGuideArticle(id,article);
  for(const block of article.querySelectorAll('pre')){
   block.tabIndex=0;
   const copy=document.createElement('button');copy.className='btn tiny';copy.textContent='Copy code';
   copy.onclick=()=>run(async()=>{await copyTextToClipboard(block.textContent);notify('Code copied.')});
   block.before(copy);
  }
  applyDetailsState(article);
 }
 markGuideTopic(article,anchor);
 renderGuideIndex();
 if(reveal){
  if(!$('guideIndexPanel').hidden&&$('guides').clientWidth<760)$('guideToggle').click();
  article.focus({preventScroll:true});
  const target=(anchor&&document.getElementById('guide-'+anchor))||article;
  target.scrollIntoView({block:'start'});
 }
}
function renderGuideIndex(){
 const list=$('guideTopics');
 const query=$('guideSearch').value.trim().toLowerCase();
 const groups=[...GUIDE_GROUPS];
 const allManuals=manuals||{};
 const known=new Set(groups.flatMap(group=>group.ids));
 const extras=Object.keys(allManuals).filter(id=>!known.has(id));
 if(extras.length)groups.push({id:'more',label:'More Guides',ids:extras});
 let matches=0,total=0;
 const links=[];
 for(const group of groups){
  const ids=group.ids.filter(id=>allManuals[id]);
  total+=ids.length;
  const matching=ids.filter(id=>guideMatches(allManuals[id],query));
  if(!matching.length)continue;
  const groupItem=document.createElement('li');groupItem.className='guide-group-label';groupItem.textContent=group.label;links.push(groupItem);
  for(const id of matching){
   matches++;
   const guide=allManuals[id];
   const item=document.createElement('li');item.className='guide-topic';
   const button=document.createElement('button');button.type='button';button.className='guide-topic-button';
   if(id===selectedGuide)button.setAttribute('aria-current','page');
   const title=document.createElement('strong');title.textContent=guide.title;button.append(title);
   if(query){
    const snippetText=guideSnippet(guide,query);
    if(snippetText){const snippet=document.createElement('small');appendHighlighted(snippet,snippetText,query);button.append(snippet);}
   }
   button.onclick=()=>showGuide(id,'',true);
   item.append(button);links.push(item);
  }
 }
 list.replaceChildren(...links);
 if(!links.length){
  const empty=document.createElement('li');empty.className='empty-state';empty.textContent='No matching guides.';list.append(empty);
 }
 const status=$('guideSearchStatus');
 if(status)status.textContent=query?`${matches} matching ${matches===1?'guide':'guides'}`:`${total} guides`;
}
$('guideSearch').oninput=renderGuideIndex;
$('guideContent').onclick=event=>{
 const tocLink=event.target.closest('a[data-toc-anchor]');
 if(tocLink){
  event.preventDefault();
  markGuideTopic($('guideContent'),tocLink.dataset.tocAnchor);
  const target=document.getElementById('guide-'+tocLink.dataset.tocAnchor);
  if(target){target.scrollIntoView({behavior:'smooth',block:'start'});target.setAttribute('tabindex','-1');target.focus({preventScroll:true});}
  return;
 }
 const link=event.target.closest('a[data-guide]');
 if(!link)return;
 event.preventDefault();
 if(link.dataset.guide===selectedGuide){
  markGuideTopic($('guideContent'),link.dataset.anchor);
  const target=link.dataset.anchor&&document.getElementById('guide-'+link.dataset.anchor);
  if(target){target.scrollIntoView({behavior:'smooth',block:'start'});target.setAttribute('tabindex','-1');target.focus({preventScroll:true});}
  return;
 }
 showGuide(link.dataset.guide,link.dataset.anchor,true);
};
