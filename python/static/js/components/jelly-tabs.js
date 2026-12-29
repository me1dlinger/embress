Vue.component("jelly-tabs", {
  delimiters: ["[[", "]]"],
  props: {
    options: { type: Array, default: () => [] },
    value: { type: String, default: "" },
    variant: { type: String, default: "segment" },
  },
  data() {
    return {
      ready: false,
      left: 0,
      top: 0,
      width: 0,
      height: 0,
      flowDir: "right",
    };
  },
  computed: {
    indicatorStyle() {
      return {
        width: this.width + "px",
        height: this.height + "px",
        transform: "translate(" + this.left + "px, " + this.top + "px)",
      };
    },
  },
  watch: {
    value() {
      this.$nextTick(() => this.updateIndicator(true));
    },
    options: {
      deep: true,
      handler() {
        this.$nextTick(() => this.updateIndicator(false));
      },
    },
  },
  mounted() {
    this.$nextTick(() => this.updateIndicator(false));
  },
  beforeDestroy() {
    if (this._ro) {
      this._ro.disconnect();
      this._ro = null;
    }
    if (this._blobAnim) {
      this._blobAnim.cancel();
      this._blobAnim = null;
    }
  },
  methods: {
    choose(value) {
      if (this.value === value) return;
      this.$emit("input", value);
    },
    updateIndicator(animated) {
      const root = this.$el;
      if (!root) return;
      if (!this._ro && typeof ResizeObserver !== "undefined") {
        this._ro = new ResizeObserver(() => {
          this.updateIndicator(false);
        });
        this._ro.observe(root);
      }
      const active = root.querySelector(".jelly-tab.active");
      if (!active) return;
      const rootRect = root.getBoundingClientRect();
      const rect = active.getBoundingClientRect();
      const left = rect.left - rootRect.left + root.scrollLeft;
      const top = rect.top - rootRect.top + root.scrollTop;
      const width = rect.width;
      const height = rect.height;
      const prevLeft = this.left;
      const prevTop = this.top;
      const prevWidth = this.width;
      const moved =
        prevWidth > 0 &&
        (Math.abs(left - prevLeft) > 0.5 ||
          Math.abs(width - prevWidth) > 0.5 ||
          Math.abs(top - prevTop) > 0.5);
      if (animated && moved) {
        const prevCenter = prevLeft + prevWidth / 2;
        const nextCenter = left + width / 2;
        const direction = nextCenter >= prevCenter ? "right" : "left";
        this.flowDir = direction;
        this.triggerJellyFlow(direction, Math.abs(nextCenter - prevCenter));
      }
      this.left = left;
      this.top = top;
      this.width = width;
      this.height = height;
      if (!this.ready) {
        requestAnimationFrame(() => {
          this.ready = true;
        });
      }
    },
    triggerJellyFlow(direction, distance) {
      const blob = this.$refs.blob;
      if (!blob) return;
      if (this._blobAnim) this._blobAnim.cancel();
      blob.style.transformOrigin =
        direction === "right" ? "left center" : "right center";
      const stretch = Math.min(1.16, 1 + distance / 420);
      const squeeze = 1 - (stretch - 1) * 0.6;
      this._blobAnim = blob.animate(
        [
          { transform: "scaleX(1) scaleY(1)" },
          {
            transform: `scaleX(${stretch.toFixed(3)}) scaleY(${squeeze.toFixed(3)})`,
            offset: 0.42,
          },
          { transform: "scaleX(0.95) scaleY(1.06)", offset: 0.74 },
          { transform: "scaleX(1) scaleY(1)" },
        ],
        { duration: 520, easing: "cubic-bezier(0.22, 1, 0.36, 1)" }
      );
    },
  },
  template: `
    <div class="jelly-tabs" :class="'jelly-' + variant + (ready ? ' jelly-ready' : '')">
      <span class="jelly-indicator" :data-dir="flowDir" :style="indicatorStyle" aria-hidden="true">
        <span class="jelly-blob" ref="blob"></span>
      </span>
      <button v-for="opt in options" :key="opt.value" type="button" class="jelly-tab"
        :class="{ active: value === opt.value }" @click="choose(opt.value)">
        <i v-if="opt.icon" class="bi" :class="opt.icon"></i>
        <span>[[ opt.label ]]</span>
      </button>
    </div>
  `,
});