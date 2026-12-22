(function () {
Vue.component("path-input", {
  delimiters: ["[[", "]]"],
  props: {
    value: { type: String, default: "" },
    mode: { type: String, default: "any" }, // directory | file | any
    placeholder: { type: String, default: "" },
  },
  data() {
    return {
      checkState: "idle", // idle | checking | ok | missing | mismatch
      checkMessage: "",
      checkTimer: null,
      checkSeq: 0,
    };
  },
  computed: {
    prefixIcon() {
      if (this.mode === "directory") return "bi-folder";
      if (this.mode === "file") return "bi-file-earmark";
      return "bi-folder2-open";
    },
    affixClass() {
      return {
        invalid: this.checkState === "missing" || this.checkState === "mismatch",
      };
    },
  },
  watch: {
    value() {
      this.onValueChange();
    },
  },
  beforeDestroy() {
    clearTimeout(this.checkTimer);
  },
  methods: {
    onValueChange() {
      const path = (this.value || "").trim();
      clearTimeout(this.checkTimer);
      if (!path) {
        this.checkSeq += 1;
        this.checkState = "idle";
        this.checkMessage = "";
        return;
      }
      this.scheduleCheck();
    },
    onInput(event) {
      this.$emit("input", event.target.value);
    },
    onBlur() {
      const path = (this.value || "").trim();
      if (!path) return;
      clearTimeout(this.checkTimer);
      this.checkPath();
    },
    onEnter() {
      this.$emit("enter");
    },
    scheduleCheck() {
      clearTimeout(this.checkTimer);
      const seq = ++this.checkSeq;
      this.checkState = "checking";
      this.checkMessage = "正在校验路径…";
      this.checkTimer = setTimeout(() => this.checkPath(seq), 320);
    },
    async checkPath(seq) {
      const path = (this.value || "").trim();
      if (!path) {
        this.checkState = "idle";
        this.checkMessage = "";
        return;
      }
      if (seq === undefined) {
        seq = ++this.checkSeq;
      }
      this.checkState = "checking";
      this.checkMessage = "正在校验路径…";
      try {
        const data = await this.$root.auth_fetch(
          "/api/fs/stat?path=" + encodeURIComponent(path)
        );
        if (seq !== this.checkSeq) return;
        if (!data.success) {
          this.checkState = "missing";
          this.checkMessage = data.message || "路径校验失败";
          return;
        }
        if (!data.exists) {
          this.checkState = "missing";
          this.checkMessage = data.message || "路径不存在于媒体库中";
          return;
        }
        if (this.mode === "directory" && data.type !== "directory") {
          this.checkState = "mismatch";
          this.checkMessage = "这是一个文件，请选择目录";
          return;
        }
        if (this.mode === "file" && data.type !== "file") {
          this.checkState = "mismatch";
          this.checkMessage = "这是一个目录，请选择文件";
          return;
        }
        this.checkState = "ok";
        this.checkMessage = data.type === "directory" ? "目录有效" : "文件有效";
        this.$emit("verified", data);
      } catch (error) {
        if (seq !== this.checkSeq) return;
        this.checkState = "missing";
        this.checkMessage = "路径校验失败：网络错误";
      }
    },
    browse() {
      this.$root.openPicker({
        mode: this.mode,
        startPath: this.value,
        onSelect: (path) => {
          this.$emit("input", path);
          this.$emit("change", path);
        },
      });
    },
  },
  template: `
    <div class="path-input">
      <div class="field-affix" :class="affixClass">
        <i class="bi" :class="prefixIcon"></i>
        <input type="text" class="input" :value="value" :placeholder="placeholder" autocomplete="off"
          @input="onInput" @blur="onBlur" @keyup.enter="onEnter" />
        <span v-if="checkState === 'checking'" class="spinner path-spinner"></span>
        <i v-else-if="checkState === 'ok'" class="bi bi-check-circle-fill path-state ok"></i>
        <i v-else-if="checkState === 'missing' || checkState === 'mismatch'"
          class="bi bi-exclamation-circle-fill path-state error"></i>
        <button type="button" class="btn btn-soft btn-sm path-browse" @click="browse" title="浏览媒体库">
          <i class="bi bi-folder2-open"></i>浏览
        </button>
      </div>
      <div v-if="checkMessage" class="hint path-check" :class="checkState">[[ checkMessage ]]</div>
    </div>
  `,
});
})();
