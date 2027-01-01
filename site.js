const $ = s=>document.querySelector(s);
const menu=$('#hamburger');
function toggle(on){ menu.setAttribute('aria-expanded',String(on));$('#nav').classList.toggle('open',on) }
menu.onclick=()=>toggle(menu.getAttribute('aria-expanded')!=='true');
document.addEventListener('keydown',e=>{if(e.key==='Escape')toggle(false)});
document.addEventListener('click',e=>{if(!e.target.closest('#hamburger'))toggle(false)});
const popup=$('#player'),film=$('video');
let key,started,half;
function log(event){window.trackSite?.(event,{video_title:key,video_percent:Math.round(100*film.currentTime/film.duration)||0})}
document.querySelectorAll('[data-demo],[data-walk]').forEach(a=>{
 a.onclick=e=>{
 if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
 e.preventDefault();
 const id=a.dataset.demo||a.dataset.walk, recap=!!a.dataset.walk;
 key=(recap?'guide_':'demo_')+id;
 const [name,note]=recap?[$('h1').textContent,'Silent step recap. Pause at any time or use the written steps.']:movies[id];
 $('#vtitle').textContent=name;$('#note').textContent=note;
 started=half=false;film.replaceChildren();film.src=a.href;film.setAttribute('aria-label',name);
 const track=document.createElement('track');track.kind=recap?'chapters':'captions';track.label='English';track.srclang='en';
 track.src=a.href.replace('.mp4','.vtt');film.append(track);
 popup.showModal();document.body.style.overflow='hidden';film.play().catch(()=>{});
 }});
film.onplaying=()=>{if(!started){started=true;log('video_start')}};
film.ontimeupdate=()=>{if(!half&&film.currentTime>=film.duration/2){half=true;log('video_progress')}};
film.onended=()=>{log('video_complete');started=half=false};
popup.onclose=()=>{film.pause();film.removeAttribute('src');film.replaceChildren();film.load();document.body.style.overflow=''};
popup.onclick=e=>{if(e.target===popup)popup.close()};
$('#close').onclick=()=>popup.close();
const guideTerms={
 voice:'quick command shortcut control option space follow up pointer circle arrow live stop end mute disconnect read long thread discussion review scroll draft typo undo web public search lookup question research sources links citation followup software release date version ai speech check recognition correction product names openai claude wake word side conversation talk me through check online again stalled scroll recovery dictation direct live control remote typing floating panels billable resources voice approval spoken confirmation payment permanent deletion finder empty bin recording approve yes no permissions disconnect the voice assistant interrupt resume retry',
 'menu-bar':'paper plane overlay settings language mute full app',
 proactive:'proactive mode goals schedule automatic autonomy trigger event shortcut ai brief folder report',
 'voice-goals':'voice goals alert chime speech snooze offline reminders',
 missions:'missions autonomous automation desktop terra textedit verify',
 'sort-copies':'free mission organize organise folders files local sorted',
 walkthroughs:'walkthroughs arrows numbered lessons floating cards chart palette preview',
 'api-key':'keychain credentials',costs:'pricing spend budget limits web search ai speech check fees'
};
const search=$('.search input');if(search)search.oninput=()=>{
 let count=0;const q=search.value.trim().toLowerCase();
 document.querySelectorAll('.guides a').forEach(a=>{
   const words=(a.textContent.replace(/^([0-9]+)/,'$1 ')+' '+(guideTerms[a.dataset.item]||'')).toLowerCase().split(/[^a-z0-9]+/);
   a.hidden=!q.split(/[^a-z0-9]+/).every(part=>words.some(word=>word.startsWith(part)));
   if(!a.hidden)count++;
 });
 $('.none').hidden=count!==0;
};
const minutes=$('#minutes');
if(minutes){
 minutes.oninput=()=>{$('#amount').textContent='$'+(.07*minutes.value).toFixed(2);$('#duration').textContent=minutes.value+' min'};
 minutes.onchange=()=>window.trackSite?.('estimate_cost',{minutes:Number(minutes.value)});
}
const copy=$('.copy');
if(copy)copy.onclick=async()=>{const el=$('pre code');try{await navigator.clipboard.writeText(el.textContent);copy.textContent='Copied';window.trackSite?.('copy_setup',{guide_name:document.body.dataset.guide})}catch{const r=document.createRange();r.selectNodeContents(el);getSelection().removeAllRanges();getSelection().addRange(r);copy.textContent='Selected · press ⌘C'}};
const last=$('ol li:last-child');if(last){
 const observer=new IntersectionObserver(entries=>{if(entries[0].isIntersecting){window.trackSite?.('last_step_view',{guide_name:document.body.dataset.guide});observer.disconnect()}},{threshold:.6});
 observer.observe(last);
}
