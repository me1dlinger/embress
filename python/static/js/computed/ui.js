(function () {
  window.Embress = window.Embress || {};

  // navItems, navIndicatorStyle, schedulerTagClass, organizeTagClass, pickerCrumbs, pickerFilteredDirs, pickerFilteredFiles
  window.Embress.computedUi = {
    navItems() {
      return [
        { key: "dashboard", label: "仪表板", icon: "bi-speedometer2" },
        { key: "history", label: "扫描历史", icon: "bi-clock-history" },
        { key: "records", label: "变更记录", icon: "bi-list-ul" },
        { key: "logs", label: "日志查看", icon: "bi-file-text" },
      ];
    },
    navIndicatorStyle() {
      return {
        width: this.navIndicatorWidth + "px",
        transform: "translateX(" + this.navIndicatorLeft + "px)",
      };
    },
    schedulerTagClass() {
      if (!this.systemStatus) return "chip-outline";
      const state = this.systemStatus.scheduler_running;
      if (state === 1) return "chip-success";
      if (state === 2) return "chip-muted";
      if (state === 0) return "chip-danger";
      return "chip-outline";
    },
    organizeTagClass() {
      if (!this.systemStatus) return "chip-muted";
      return this.systemStatus.organize_enabled ? "chip-success" : "chip-muted";
    },
    pickerCrumbs() {
      const current = this.pickerCurrent || "";
      if (!current) return [];
      const parts = current.split("/").filter(Boolean);
      const crumbs = [];
      let acc = "";
      parts.forEach((part) => {
        acc = acc ? acc + "/" + part : part;
        crumbs.push({ name: part, path: acc });
      });
      return crumbs;
    },
    pickerFilteredDirs() {
      const keyword = (this.pickerKeyword || "").trim().toLowerCase();
      if (!keyword) return this.pickerDirs;
      return this.pickerDirs.filter((dir) =>
        dir.name.toLowerCase().includes(keyword)
      );
    },
    pickerFilteredFiles() {
      if (this.pickerMode === "directory") return [];
      const keyword = (this.pickerKeyword || "").trim().toLowerCase();
      if (!keyword) return this.pickerFiles;
      return this.pickerFiles.filter((file) =>
        file.name.toLowerCase().includes(keyword)
      );
    },
  };
})();
