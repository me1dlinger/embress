Vue.component("provider-model-picker", {
  delimiters: ["[[", "]]"],
  props: {
    providers: { type: Array, default: () => [] },
    providerId: { type: [String, Number], default: "" },
    modelId: { type: [String, Number], default: "" },
    disabled: { type: Boolean, default: false },
    placeholder: { type: String, default: "默认供应商" },
  },
  data() {
    return {
      menuOpen: false,
      activeProviderKey: "",
      menuStyle: { top: "0px", left: "0px", minWidth: "190px" },
    };
  },
  computed: {
    selectedProvider() {
      if (this.providerId === "" || this.providerId === null || this.providerId === undefined) {
        return null;
      }
      const key = String(this.providerId);
      return (this.providers || []).find((p) => String(p.id) === key) || null;
    },
    selectedModel() {
      if (!this.selectedProvider || this.modelId === "" || this.modelId === null || this.modelId === undefined) {
        return null;
      }
      const key = String(this.modelId);
      return (this.selectedProvider.models || []).find((m) => String(m.id) === key) || null;
    },
    activeProvider() {
      if (!this.activeProviderKey) return null;
      const key = String(this.activeProviderKey);
      return (this.providers || []).find((p) => String(p.id) === key) || null;
    },
    defaultProvider() {
      const enabled = (this.providers || []).filter((p) => p.enabled !== false);
      return enabled.find((p) => p.is_default) || enabled[0] || null;
    },
    defaultSummary() {
      const provider = this.defaultProvider;
      if (!provider) return "";
      const modelName = this.providerDefaultModelName(provider);
      return modelName ? provider.name + " · " + modelName : provider.name;
    },
    triggerLabel() {
      // 未显式指定时直接展示当前实际生效的默认供应商与默认模型
      const provider = this.selectedProvider || this.defaultProvider;
      if (!provider) return this.placeholder || "默认供应商";
      const modelName = this.selectedProvider
        ? (this.selectedModel ? this.selectedModel.name : this.providerDefaultModelName(provider))
        : this.providerDefaultModelName(provider);
      return modelName ? provider.name + " · " + modelName : provider.name;
    },
    triggerTitle() {
      if (!this.selectedProvider && this.defaultProvider) {
        return "未单独指定，跟随默认：" + this.triggerLabel;
      }
      return this.triggerLabel;
    },
  },
  watch: {
    activeProviderKey() {
      this.$nextTick(() => this.fitMenu());
    },
  },
  mounted() {
    this._onDocClick = (event) => {
      if (!this.menuOpen) return;
      if (!this.$el || !this.$el.contains(event.target)) {
        this.closeMenu();
      }
    };
    this._onDocKeydown = (event) => {
      if (!this.menuOpen) return;
      if (event.key !== "Escape" && event.key !== "Esc") return;
      event.stopPropagation();
      event.preventDefault();
      this.closeMenu();
    };
    this._onViewportChange = (event) => {
      if (!this.menuOpen) return;
      if (
        event &&
        event.target &&
        event.target.nodeType === 1 &&
        this.$refs.menu &&
        this.$refs.menu.contains(event.target)
      ) {
        return;
      }
      this.closeMenu();
    };
    document.addEventListener("click", this._onDocClick, true);
    document.addEventListener("keydown", this._onDocKeydown, true);
    document.addEventListener("scroll", this._onViewportChange, true);
    window.addEventListener("resize", this._onViewportChange);
  },
  beforeDestroy() {
    document.removeEventListener("click", this._onDocClick, true);
    document.removeEventListener("keydown", this._onDocKeydown, true);
    document.removeEventListener("scroll", this._onViewportChange, true);
    window.removeEventListener("resize", this._onViewportChange);
  },
  methods: {
    providerDefaultModelName(provider) {
      if (!provider) return "";
      if (provider.model) return provider.model;
      const models = provider.models || [];
      return models.length ? models[0].name : "";
    },
    toggleMenu() {
      if (this.disabled) return;
      if (this.menuOpen) {
        this.closeMenu();
        return;
      }
      this.menuOpen = true;
      this.activeProviderKey = this.selectedProvider
        ? String(this.selectedProvider.id)
        : "";
      this.updatePosition();
    },
    closeMenu() {
      this.menuOpen = false;
      this.activeProviderKey = "";
    },
    updatePosition() {
      const trigger = this.$refs.trigger;
      if (!trigger) return;
      const rect = trigger.getBoundingClientRect();
      this._triggerRect = rect;
      this.menuStyle = {
        top: rect.bottom + 6 + "px",
        left: rect.left + "px",
        minWidth: rect.width + "px",
      };
      this.$nextTick(() => this.fitMenu());
    },
    fitMenu() {
      const menu = this.$refs.menu;
      const rect = this._triggerRect;
      if (!menu || !rect) return;
      const width = menu.offsetWidth || 0;
      const height = menu.offsetHeight || 0;
      const margin = 8;
      let left = rect.left;
      let top = rect.bottom + 6;
      if (left + width > window.innerWidth - margin) {
        left = Math.max(margin, window.innerWidth - width - margin);
      }
      if (top + height > window.innerHeight - margin) {
        top = Math.max(margin, rect.top - height - 6);
      }
      this.menuStyle = {
        top: top + "px",
        left: left + "px",
        minWidth: rect.width + "px",
      };
    },
    chooseDefault() {
      this.closeMenu();
      this.$emit("change", { providerId: "", modelId: "" });
    },
    hoverProvider(provider) {
      this.activeProviderKey = String(provider.id);
    },
    clickProvider(provider) {
      this.activeProviderKey = String(provider.id);
      this.$nextTick(() => this.fitMenu());
    },
    chooseModel(provider, model) {
      this.closeMenu();
      this.$emit("change", {
        providerId: provider.id,
        modelId: model ? model.id : "",
      });
    },
  },
  template: `
    <div class="pm-picker" :class="{ 'is-open': menuOpen, 'is-disabled': disabled }">
      <button type="button" class="pm-trigger" ref="trigger" :disabled="disabled"
        :title="triggerTitle" :aria-expanded="menuOpen ? 'true' : 'false'" @click.stop="toggleMenu">
        <i class="bi bi-hdd-network pm-trigger-icon"></i>
        <span class="pm-trigger-label">[[ triggerLabel ]]</span>
        <span v-if="!selectedProvider && defaultProvider" class="pm-badge pm-trigger-badge"
          title="未单独指定，跟随默认供应商与默认模型">默认</span>
        <i class="bi pm-trigger-caret" :class="menuOpen ? 'bi-chevron-up' : 'bi-chevron-down'"></i>
      </button>
      <div v-if="menuOpen" class="pm-menu" ref="menu" :style="menuStyle" role="menu">
        <div class="pm-col pm-col-providers">
          <button type="button" class="pm-item" :class="{ active: !selectedProvider }" @click="chooseDefault"
            :title="defaultSummary ? '跟随默认：' + defaultSummary : '跟随默认供应商'">
            <i class="bi bi-stars pm-item-icon"></i>
            <span class="pm-item-label">跟随默认<template v-if="defaultSummary">（[[ defaultSummary ]]）</template></span>
            <i v-if="!selectedProvider" class="bi bi-check2 pm-check"></i>
          </button>
          <button v-for="p in providers" :key="p.id" type="button" class="pm-item"
            :class="{ active: selectedProvider && String(selectedProvider.id) === String(p.id), current: activeProviderKey === String(p.id), muted: !p.enabled }"
            @mouseenter="hoverProvider(p)" @click="clickProvider(p)">
            <i class="bi bi-hdd-network pm-item-icon"></i>
            <span class="pm-item-label">[[ p.name ]]</span>
            <span v-if="p.is_default" class="pm-badge">默认</span>
            <i class="bi bi-chevron-right pm-arrow"></i>
          </button>
        </div>
        <div v-if="activeProvider" class="pm-col pm-col-models">
          <div class="pm-col-title">[[ activeProvider.name ]] 的模型</div>
          <button type="button" class="pm-item"
            :class="{ active: selectedProvider && String(selectedProvider.id) === String(activeProvider.id) && !selectedModel }"
            @click="chooseModel(activeProvider, null)">
            <i class="bi bi-cpu pm-item-icon"></i>
            <span class="pm-item-label">默认模型<template v-if="providerDefaultModelName(activeProvider)">（[[ providerDefaultModelName(activeProvider) ]]）</template></span>
            <i v-if="selectedProvider && String(selectedProvider.id) === String(activeProvider.id) && !selectedModel" class="bi bi-check2 pm-check"></i>
          </button>
          <button v-for="m in (activeProvider.models || [])" :key="m.id" type="button" class="pm-item"
            :class="{ active: selectedModel && String(selectedModel.id) === String(m.id) }"
            @click="chooseModel(activeProvider, m)">
            <i class="bi bi-cpu pm-item-icon"></i>
            <span class="pm-item-label">[[ m.name ]]</span>
            <i v-if="selectedModel && String(selectedModel.id) === String(m.id)" class="bi bi-check2 pm-check"></i>
          </button>
          <div v-if="!(activeProvider.models || []).length" class="pm-empty">
            暂无模型，可在「模型供应商」中添加
          </div>
        </div>
      </div>
    </div>
  `,
});