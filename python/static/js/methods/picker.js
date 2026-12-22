(function () {
  window.Embress = window.Embress || {};

  window.Embress.methodsPicker = {
    async openPicker(options = {}) {
      this.pickerMode = options.mode || "any";
      this._pickerOnSelect = options.onSelect || null;
      this.pickerVisible = true;
      this.pickerKeyword = "";
      this.pickerError = "";
      this.pickerDirs = [];
      this.pickerFiles = [];
      this.pickerHasLoaded = false;
      const start =
        typeof options.startPath === "string" ? options.startPath.trim() : "";
      let startDir = "";
      if (start) {
        try {
          const stat = await this.auth_fetch(
            "/api/fs/stat?path=" + encodeURIComponent(start)
          );
          if (stat.success && stat.exists && stat.relative_path !== null) {
            if (stat.type === "file") {
              const rel = stat.relative_path || "";
              const idx = rel.lastIndexOf("/");
              startDir = idx === -1 ? "" : rel.substring(0, idx);
            } else {
              startDir = stat.relative_path || "";
            }
          }
        } catch (error) {
          // 忽略初始路径解析失败，回退到媒体库根目录
        }
      }
      await this.loadPickerDir(startDir);
    },
    closePicker() {
      this.pickerVisible = false;
      this.pickerDirs = [];
      this.pickerFiles = [];
      this._pickerOnSelect = null;
    },
    async loadPickerDir(path) {
      this.pickerLoading = true;
      this.pickerError = "";
      try {
        const data = await this.auth_fetch(
          "/api/fs/list?path=" + encodeURIComponent(path || "")
        );
        if (!data.success) {
          this.pickerError = data.message || "目录读取失败";
          this.pickerDirs = [];
          this.pickerFiles = [];
          return;
        }
        this.pickerCurrent = data.path || "";
        this.pickerParent = data.parent;
        this.pickerDirs = data.dirs || [];
        this.pickerFiles = data.files || [];
        this.pickerTruncated = !!data.truncated;
      } catch (error) {
        this.pickerError = "目录读取失败：网络错误";
        this.pickerDirs = [];
        this.pickerFiles = [];
      } finally {
        this.pickerLoading = false;
        this.pickerHasLoaded = true;
      }
    },
    pickerGoRoot() {
      this.pickerKeyword = "";
      this.loadPickerDir("");
    },
    pickerGoUp() {
      if (!this.pickerCurrent) return;
      this.pickerKeyword = "";
      this.loadPickerDir(this.pickerParent || "");
    },
    enterPickerDir(entry) {
      this.pickerKeyword = "";
      this.loadPickerDir(entry.path);
    },
    pickerSelect(path) {
      const callback = this._pickerOnSelect;
      this.pickerVisible = false;
      this.pickerDirs = [];
      this.pickerFiles = [];
      this._pickerOnSelect = null;
      if (typeof callback === "function") callback(path);
    },
    formatFileSize(bytes) {
      if (bytes === null || bytes === undefined || isNaN(bytes)) return "";
      if (bytes < 1024) return bytes + " B";
      if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
      if (bytes < 1024 * 1024 * 1024)
        return (bytes / 1024 / 1024).toFixed(1) + " MB";
      return (bytes / 1024 / 1024 / 1024).toFixed(2) + " GB";
    },
  };
})();
