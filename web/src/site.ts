import {reactive} from 'vue'
export const site=reactive({name:'FC-Pass'})
export async function loadSite(){try{const response=await fetch('/api/v1/site');if(!response.ok)return;const data=await response.json();const old=site.name;site.name=data.site_name||'FC-Pass';if(document.title.endsWith(' · '+old))document.title=document.title.slice(0,-old.length)+site.name;else if(document.title.endsWith(' · FC-Pass'))document.title=document.title.replace(/FC-Pass$/,site.name)}catch{/* keep local fallback */}}
