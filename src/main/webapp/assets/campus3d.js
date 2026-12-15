// Vue compatibility adapter for the shared Three.js campus viewer.
window.CampusScene = {
  props: ['events','venues','entries','updated','connected','focus'],
  emits: ['select','open'],
  template: '<section ref="host" aria-label="唐岛湾校园地图"></section>',
  async mounted() {
    const host=this.$refs.host;
    try {
      const {mount}=await import('/assets/twin/panel.js');
      if(!host.isConnected)return;
      this.viewer=Vue.markRaw(mount(host,{select:name=>this.$emit('select',name),open:id=>this.$emit('open',id)}));
      this.viewer.update(this.events);this.viewer.focus(this.focus);
    } catch {if(host.isConnected)host.textContent='校园地图未载入，请刷新重试';}
  },
  watch:{events:{deep:true,handler(rows){this.viewer?.update(rows)}},focus(name){this.viewer?.focus(name)}},
  beforeUnmount(){this.viewer?.destroy()}
};
