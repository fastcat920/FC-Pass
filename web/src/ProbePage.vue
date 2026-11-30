<script setup lang="ts">
import {computed,onBeforeUnmount,ref} from 'vue'
import {bytes,type ProbeNode,type Probe} from './api'
import Icon from './Icon.vue'
import ProbeMetric from './ProbeMetric.vue'
import ProbeTrend from './ProbeTrend.vue'
import {useProbeHistory} from './use-probe-history'
import type {ProbeSeries} from './probe-chart'
const props=defineProps<{nodes:ProbeNode[]}>()
const selection=ref<{id:number;group:number;view:'metrics'|'info'}>()
const selected=computed(()=>props.nodes.find(n=>n.id===selection.value?.id && n.group_id===selection.value?.group))
const {histories,errors}=useProbeHistory(()=>selected.value && selection.value?.view==='metrics'?[selected.value]:[])
function openNode(n:ProbeNode,view:'metrics'|'info'){selection.value={id:n.id,group:n.group_id,view}}
function speed(value:number){return value>=1000?(value/1000).toFixed(2)+' Gbps':value.toFixed(2)+' Mbps'}
function groupSpeed(nodes:ProbeNode[],key:'tx_mbps'|'rx_mbps'){
 const reporting=nodes.filter(n=>ready(n,'network_ready'))
 return reporting.length?speed(reporting.reduce((total,n)=>total+Number(n.metrics?.[key]||0),0)):'—'
}
function meters(n:ProbeNode){return [
 {label:'CPU',value:n.metrics?.cpu_percent||0,ready:ready(n,'cpu_ready')},
 {label:'RAM',value:percent(n.metrics?.memory_used,n.metrics?.memory_total),ready:ready(n,'memory_ready')},
 {label:'硬盘',value:percent(n.metrics?.disk_used,n.metrics?.disk_total),ready:ready(n,'disk_ready')}
]}
const ioSeries:ProbeSeries[]=[{key:'disk_read',label:'读取',color:'#77b6ff'},{key:'disk_write',label:'写入',color:'#bd9bff'}]
const now=ref(Date.now()),clock=setInterval(()=>{now.value=Date.now()},1000)
onBeforeUnmount(()=>clearInterval(clock))
const grouped=computed(()=>{const map=new Map<number,{id:number;name:string;nodes:ProbeNode[]}>();for(const n of props.nodes){if(!map.has(n.group_id))map.set(n.group_id,{id:n.group_id,name:n.group_name,nodes:[]});map.get(n.group_id)!.nodes.push(n)}return [...map.values()]})
function ready(n:ProbeNode,flag:keyof Probe){return n.online&&n.enabled&&!!n.metrics?.[flag]}
function percent(used?:number,total?:number){return total?Math.max(0,Math.min(100,Number(used||0)/total*100)):0}
function decimal(n?:number){return Number(n||0).toFixed(2)}
function io(n?:number){return Number(n||0)>=1e9?`${decimal(Number(n)/1e9)} GB/s`:`${decimal(Number(n||0)/1e6)} MB/s`}
function stamp(value?:string|null){return value?new Date(value).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'—'}
function uptime(n:ProbeNode){
 if(!n.uptime_ready)return '—'
 const age=n.online&&n.updated_at?Math.max(0,Math.floor((now.value-Date.parse(n.updated_at))/1000)):0
 const seconds=Number(n.uptime_seconds||0)+age,pad=(v:number)=>String(v).padStart(2,'0')
 return `${Math.floor(seconds/86400)} 天 ${pad(Math.floor(seconds%86400/3600))}:${pad(Math.floor(seconds%3600/60))}:${pad(seconds%60)}`
}
function traffic(n:ProbeNode,value?:number){return n.traffic_ready?bytes(Number(value||0)):'—'}
</script>
<template>
 <div class="probe-page">
  <div class="probe-page-heading"><div><h2>节点状态</h2><p class="subtle">查看节点运行状态与实时趋势</p></div><span class="probe-live"><span></span>自动更新</span></div>
  <el-empty v-if="!grouped.length" description="当前套餐暂无可查看的节点组"/>
  <section v-for="g in grouped" :key="g.id" class="probe-group">
   <header class="status-summary"><h3>{{g.name}}</h3><span>总上行速度 <b>{{groupSpeed(g.nodes,'tx_mbps')}}</b></span><span>总下行速度 <b>{{groupSpeed(g.nodes,'rx_mbps')}}</b></span></header>
   <div class="status-scroll" tabindex="0" :aria-label="g.name+' 节点列表'">
    <table class="status-table">
     <thead><tr><th v-for="label in ['地区 / 节点','出口 IP','状态','上行','下行','CPU','RAM','硬盘','运行时长','操作']" :key="label" scope="col">{{label}}</th></tr></thead>
     <tbody><tr v-for="n in g.nodes" :key="n.id" :data-node-id="n.id">
      <th scope="row">{{n.name}}</th>
      <td><span v-if="n.exit_ipv4">{{n.exit_ipv4}}</span><span v-if="n.exit_ipv6">{{n.exit_ipv6}}</span><span v-if="!n.exit_ipv4 && !n.exit_ipv6">—</span></td>
      <td><span :class="['probe-status',{online:n.online&&n.enabled}]">{{!n.enabled?'维护中':n.online?'在线':'离线'}}</span></td>
      <td>{{ready(n,'network_ready')?speed(n.metrics?.tx_mbps||0):'—'}}</td><td>{{ready(n,'network_ready')?speed(n.metrics?.rx_mbps||0):'—'}}</td>
      <td v-for="m in meters(n)" :key="m.label"><div v-if="m.ready" class="status-meter" :class="{cpu:m.label==='CPU'}"><i :style="{width:m.value+'%'}"></i><b>{{Math.round(m.value)}}%</b></div><template v-else>—</template></td>
      <td>{{n.uptime_ready && Number(n.uptime_seconds)>=86400 ? Math.floor(Number(n.uptime_seconds)/86400)+' 天' : uptime(n).replace(/^0 天 /,'')}}</td>
      <td><div class="status-actions"><button v-for="a in (['metrics','info'] as const)" :key="a" :aria-label="n.name+(a==='metrics'?'运行监控':'节点详情')" :title="a==='metrics'?'运行监控':'节点详情'" @click="openNode(n,a)"><Icon :name="a==='metrics'?'node':'help'"/></button></div></td>
     </tr></tbody>
    </table>
   </div>
  </section>
  <el-dialog :model-value="!!selected" :title="(selected?.name||'')+' · '+(selection?.view==='metrics'?'运行监控':'节点详情')" width="min(560px, 94vw)" @close="selection=undefined">
   <article v-if="selected" class="probe-card" :data-detail-id="selected.id">
    <div v-if="selection?.view==='metrics'" class="probe-bars">
     <ProbeMetric :points="histories.get(selected.id)||[]" :error="errors.get(selected.id)" kind="cpu" label="CPU" :value="Number(selected.metrics?.cpu_percent||0)" :ready="ready(selected,'cpu_ready')"/>
     <ProbeMetric :points="histories.get(selected.id)||[]" :error="errors.get(selected.id)" kind="memory" label="内存" :value="percent(selected.metrics?.memory_used,selected.metrics?.memory_total)" :ready="ready(selected,'memory_ready')" :detail="ready(selected,'memory_ready')?bytes(selected.metrics?.memory_used||0)+' / '+bytes(selected.metrics?.memory_total||0):'等待采样'"/>
     <ProbeMetric :points="histories.get(selected.id)||[]" :error="errors.get(selected.id)" kind="disk" label="硬盘" :value="percent(selected.metrics?.disk_used,selected.metrics?.disk_total)" :ready="ready(selected,'disk_ready')" :detail="ready(selected,'disk_ready')?bytes(selected.metrics?.disk_used||0)+' / '+bytes(selected.metrics?.disk_total||0):'等待采样'"/>
    </div>
    <div class="probe-network"><div><span>↓ 下载</span><strong>{{ready(selected,'network_ready')?decimal(selected.metrics?.rx_mbps):'—'}} <small>Mbps</small></strong></div><div><span>↑ 上传</span><strong>{{ready(selected,'network_ready')?decimal(selected.metrics?.tx_mbps):'—'}} <small>Mbps</small></strong></div></div>
    <div class="probe-traffic" data-testid="probe-traffic">
     <span></span><span>↑ 上传</span><span>↓ 下载</span>
     <span>今日</span><strong>{{traffic(selected,selected.traffic_today_tx_bytes)}}</strong><strong>{{traffic(selected,selected.traffic_today_rx_bytes)}}</strong>
     <span>近 30 天</span><strong>{{traffic(selected,selected.traffic_30d_tx_bytes)}}</strong><strong>{{traffic(selected,selected.traffic_30d_rx_bytes)}}</strong>
    </div>
    <div v-if="selection?.view==='metrics'" class="probe-io"><div class="probe-io-heading"><span>主磁盘 I/O</span><small>{{selected.metrics?.disk_device||''}}</small></div><div class="probe-io-legend"><span class="probe-io-read">读 <strong>{{ready(selected,'disk_io_ready')?io(selected.metrics?.disk_read_bytes_per_second):'—'}}</strong></span><span class="probe-io-write">写 <strong>{{ready(selected,'disk_io_ready')?io(selected.metrics?.disk_write_bytes_per_second):'—'}}</strong></span></div><ProbeTrend :points="histories.get(selected.id)||[]" :series="ioSeries" label="io" :error="errors.get(selected.id)"/></div>
    <div class="probe-bottom"><div><span>网络连接数</span><strong>{{ready(selected,'connections_ready')?Number(selected.metrics?.tcp_connections||0)+Number(selected.metrics?.udp_sockets||0):'—'}}</strong><small>{{ready(selected,'connections_ready')?`TCP ${selected.metrics?.tcp_connections||0} · UDP ${selected.metrics?.udp_sockets||0}`:'暂无数据'}}</small></div><div><span>服务器负载</span><strong>{{ready(selected,'load_ready')?decimal(selected.metrics?.load1):'—'}}</strong><small>{{ready(selected,'load_ready')?`${decimal(selected.metrics?.load1)} / ${decimal(selected.metrics?.load5)} / ${decimal(selected.metrics?.load15)}`:'暂无数据'}}</small></div></div>
    <dl class="probe-times"><div><dt>已运行</dt><dd>{{uptime(selected)}}</dd></div><div><dt>最后上报</dt><dd>{{stamp(selected.last_report_at)}}</dd></div><div><dt>首次上线</dt><dd>{{stamp(selected.first_connected_at)}}</dd></div></dl>
    <div class="probe-timezone">统计与时间：UTC+8</div>
   </article>
  </el-dialog>
 </div>
</template>

<style scoped>
.probe-group{background:var(--surface);border:1px solid var(--border);border-radius:12px;overflow:hidden;margin-bottom:18px}
.status-summary,.status-actions{display:flex;align-items:center;gap:12px}
.status-summary{padding:16px 20px;gap:clamp(14px,3vw,48px);flex-wrap:wrap}
.status-summary h3{margin:0;padding:5px 12px;background:var(--el-fill-color-light);border-radius:20px;font-size:15px}
.status-summary span{font-size:13px;color:var(--muted)}
.status-summary b{color:var(--el-text-color-primary);font-variant-numeric:tabular-nums}
.status-scroll{overflow-x:auto}
.status-table{width:100%;border-collapse:collapse;text-align:center;font-variant-numeric:tabular-nums}
.status-table th,.status-table td{padding:12px 8px;border-top:1px solid var(--border)}
.status-table thead th{font-size:12px;color:var(--muted);white-space:nowrap}
.status-table tbody th{max-width:160px;overflow-wrap:anywhere}
.status-table td{white-space:nowrap}.status-table td:nth-child(2) span{display:block}
.status-meter{position:relative;min-width:65px;background:var(--el-fill-color);border-radius:4px;overflow:hidden;padding:4px}
.status-meter i{position:absolute;inset:0 auto 0 0;background:var(--el-color-primary-light-5)}
.status-meter.cpu i{background:var(--el-color-danger-light-5)}
.status-meter b{position:relative;font-size:13px}
.status-actions{justify-content:center;gap:4px}
.status-actions button{display:grid;place-items:center;width:34px;height:34px;border-radius:50%;background:var(--el-fill-color-light);border:1px solid var(--border);color:inherit;cursor:pointer}
.status-actions button:hover{color:var(--el-color-primary)}
.status-actions button:focus-visible,.status-scroll:focus-visible{outline:2px solid var(--el-color-primary);outline-offset:-2px}
@media(max-width:700px){.status-summary{gap:8px 14px;padding:12px}.status-actions button{width:40px;height:40px}}
</style>
