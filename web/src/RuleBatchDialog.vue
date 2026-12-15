<script setup lang="ts">
import {computed,reactive,ref,watch} from 'vue'
import {ElMessage} from 'element-plus'
import Icon from './Icon.vue'
import EgressSelect from './EgressSelect.vue'
import {egressChoices,egressValue,splitEgress} from './egress-options'
import type {RuleEgressGroup} from './api'
import type {Rule,RuleNode,RuleBatchPatch} from './api'

const props=defineProps<{modelValue:boolean;rules:Rule[];nodes:RuleNode[];egressGroups?:RuleEgressGroup[];busy:boolean;limitsLabel:string}>()
const emit=defineEmits<{
 'update:modelValue':[value:boolean]
 save:[value:{ids:number[];patch:RuleBatchPatch}]
 toggle:[value:{ids:number[];enabled:boolean}]
}>()
const form=reactive<RuleBatchPatch>({})
const advanced=ref<string[]>([])
watch(()=>props.modelValue,open=>{if(open){for(const key of Object.keys(form) as (keyof RuleBatchPatch)[])delete form[key];advanced.value=[]}})
function clearField(key:keyof RuleBatchPatch){delete form[key]}
const selectedIngress=computed({
 get:()=>form.ingress_group_id ? -form.ingress_group_id : form.node_id,
 set:(value:number|undefined)=>{
  delete form.node_id
  delete form.ingress_group_id
  if(value && value<0)form.ingress_group_id=-value
  else if(value)form.node_id=value
 }
})
function effectiveProtocol(rule:Rule){return form.protocol || rule.protocol || 'tcp'}
const hasTLS=computed(()=>props.rules.some(r=>r.tls_inbound_id || r.origin_tls?.enabled))
watch(()=>form.protocol,protocol=>{
 if(protocol==='udp'){
  delete form.proxy_accept_enabled
  delete form.proxy_send_enabled
 }
})
function groupAvailable(group:RuleEgressGroup){
 return props.rules.every(r=>group.ingress_members?.some(m=>m.enabled && m.direct &&
  (effectiveProtocol(r)==='udp'||!m.tls_only) && (effectiveProtocol(r)==='tcp'||!m.deny_udp)))
}
const hasSharedTLS=computed(()=>props.rules.some(r=>!!r.tls_inbound_id))
const hasUDP=computed(()=>props.rules.some(r=>effectiveProtocol(r)!=='tcp'))
const ingressNodes=computed(()=>props.nodes.filter(n=>n.ingress_enabled))
function udpIngressAllowed(node:RuleNode){return !node.deny_udp_ingress_creation||props.rules.every(r=>effectiveProtocol(r)==='tcp'||(r.protocol==='udp'&&r.node_id===node.id))}
const ingressIDs=computed(()=>[...new Set(props.rules.map(r=>form.node_id??r.node_id))])
const directAllowed=computed(()=>ingressIDs.value.every(id=>props.nodes.some(n=>n.id===id&&n.allow_direct)))
const exitNodes=computed(()=>props.nodes.filter(n=>n.tunnel_exit_enabled&&
 ingressIDs.value.every(id=>id!==n.id&&n.allowed_ingress_ids.includes(id))&&
 (!n.tunnel_protocol.endsWith('_udp')||props.rules.every(r=>r.protocol==='udp'))))

const exitChoices=computed(()=>{if(!props.rules.length)return [];if(form.ingress_group_id)return [{value:'node:0',name:'#0 不使用隧道，直接转发',kind:'direct' as const}];const choices=egressChoices(props.nodes,props.egressGroups||[],ingressIDs.value[0]||0,hasUDP.value?'udp':'tcp');return choices.filter(o=>props.rules.every(r=>egressChoices(props.nodes,props.egressGroups||[],form.node_id??r.node_id,effectiveProtocol(r)).some(v=>v.value===o.value)))})
const selectedEgress=computed({get:()=>form.egress_node_id==null&&form.egress_group_id==null?undefined:egressValue(form.egress_node_id,form.egress_group_id),set:(v:string|undefined)=>{delete form.egress_node_id;delete form.egress_group_id;if(v){const x=splitEgress(v);if(x.egress_group_id)form.egress_group_id=x.egress_group_id;else form.egress_node_id=x.egress_node_id}}})
watch(exitChoices,()=>{if(selectedEgress.value&&!exitChoices.value.some(o=>o.value===selectedEgress.value))selectedEgress.value=undefined})
function submit(){
 if(props.busy)return
 if(form.ingress_group_id && !props.egressGroups?.some(g=>g.id===form.ingress_group_id && groupAvailable(g))){ElMessage.warning('所选分组没有支持该协议的可用入口');return}
 if(form.ingress_group_id && props.rules.some(r=>r.egress_node_id||r.egress_group_id) && form.egress_node_id!==0){ElMessage.warning('分组入口仅支持直转，请在出口选择直接转发');return}
 if(form.node_id&&ingressNodes.value.some(n=>n.id===form.node_id&&!udpIngressAllowed(n))){ElMessage.warning('所选入口禁止创建新的 UDP 入站规则');return}
 const patch:RuleBatchPatch={}
 for(const key of ['protocol','node_id','ingress_group_id','egress_node_id','egress_group_id','balance','proxy_accept_enabled','proxy_send_enabled'] as const){
  const value=form[key]
  if(value!==undefined&&value!==null&&value!=='')Object.assign(patch,{[key]:value})
 }
 if(!Object.keys(patch).length){ElMessage.warning('请选择至少一个需要更新的字段');return}
 emit('save',{ids:props.rules.map(r=>r.id),patch})
}
</script>

<template>
 <el-dialog :model-value="modelValue" @update:model-value="emit('update:modelValue',$event)" :title="`批量编辑 ${rules.length} 条规则`" width="480px" top="6vh" class="managed-form-dialog" :close-on-click-modal="!busy" :close-on-press-escape="!busy" :show-close="!busy">
  <p class="subtle">留空保持原值。保存后由节点同步生效，受影响的现有连接可能断开。</p>
  <el-form label-position="top" :disabled="busy" @submit.prevent="submit">
   <el-form-item label="协议（留空不更新）">
    <el-select v-model="form.protocol" clearable @clear="clearField('protocol')" placeholder="保持原协议" data-testid="batch-rule-protocol">
     <el-option label="TCP" value="tcp"/>
     <el-option label="UDP" value="udp" :disabled="hasTLS"/>
    </el-select>
    <span v-if="hasTLS" class="field-tip">所选规则包含共享 TLS 入站或回源 TLS，仅支持 TCP。</span>
    <span v-else-if="form.protocol==='udp'" class="field-tip">切换到 UDP 会关闭 Proxy Protocol 接收和发送。</span>
   </el-form-item>
   <el-form-item label="入口（留空不更新）">
    <el-select v-model="selectedIngress" clearable @clear="selectedIngress=undefined" placeholder="保持原入口" :disabled="hasSharedTLS" data-testid="batch-rule-ingress">
     <el-option v-for="g in egressGroups" :key="-g.id" :label="'服务器分组 · '+g.name" :value="-g.id" :disabled="!groupAvailable(g)"/>
     <el-option v-for="n in ingressNodes" :key="n.id" :label="n.name+(!udpIngressAllowed(n)?'（禁止新增 UDP 入站）':'')" :value="n.id" :disabled="!udpIngressAllowed(n)"/>
    </el-select>
    <span class="field-tip">{{hasSharedTLS?'共享 TLS 规则切换入口时，请逐条选择新节点的共享 TLS 入口。':'切换到分组时保留各规则原端口，遇到冲突整批取消。切换到其他单节点时重新分配端口。'}}</span>
   </el-form-item>
   <el-form-item label="出口（留空不更新）">
    <EgressSelect v-model="selectedEgress" :options="exitChoices" clearable @clear="selectedEgress=undefined" placeholder="保持原出口" data-testid="batch-rule-egress"/>
   </el-form-item>
   <el-collapse v-model="advanced">
    <el-collapse-item title="高级选项（留空不更新）" name="advanced">
     <el-form-item label="负载均衡策略">
      <el-select v-model="form.balance" clearable @clear="clearField('balance')" placeholder="保持原策略" data-testid="batch-rule-balance">
       <el-option label="随机" value="random"/><el-option label="轮询" value="round_robin"/><el-option label="最少连接" value="least_connections"/>
      </el-select>
     </el-form-item>
     <el-form-item label="接受 Proxy Protocol">
      <el-select v-model="form.proxy_accept_enabled" clearable @clear="clearField('proxy_accept_enabled')" placeholder="保持原设置" :disabled="hasSharedTLS" data-testid="batch-rule-proxy-accept">
       <el-option label="关闭" :value="false"/><el-option label="开启" :value="true" :disabled="hasUDP"/>
      </el-select>
      <span v-if="hasSharedTLS" class="field-tip">共享 TLS 入站的接收设置由管理员统一配置。</span>
     </el-form-item>
     <el-form-item label="发送 Proxy Protocol">
      <el-select v-model="form.proxy_send_enabled" clearable @clear="clearField('proxy_send_enabled')" placeholder="保持原设置" data-testid="batch-rule-proxy-send">
       <el-option label="关闭" :value="false"/><el-option label="开启" :value="true" :disabled="hasUDP"/>
      </el-select>
      <span v-if="hasUDP" class="field-tip">所选规则包含 UDP，只能保持或关闭 Proxy Protocol。</span>
     </el-form-item>
     <p class="field-tip">{{limitsLabel}}</p>
    </el-collapse-item>
   </el-collapse>
  </el-form>
  <div class="batch-state-actions">
   <el-button :disabled="busy" @click="emit('toggle',{ids:rules.map(r=>r.id),enabled:false})"><Icon name="pause"/>暂停选中规则</el-button>
   <el-button :disabled="busy" @click="emit('toggle',{ids:rules.map(r=>r.id),enabled:true})"><Icon name="play"/>恢复选中规则</el-button>
  </div>
  <template #footer><el-button :disabled="busy" @click="emit('update:modelValue',false)">取消</el-button><el-button type="primary" :loading="busy" @click="submit">确定</el-button></template>
 </el-dialog>
</template>

<style scoped>
.batch-state-actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:18px}
.batch-state-actions .el-button{margin-left:0}
</style>
