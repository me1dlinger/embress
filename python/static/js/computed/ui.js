(function () {
  window.Embress = window.Embress || {};

  // navItems, navIndicatorStyle, schedulerTagClass, organizeTagClass, pickerCrumbs, pickerFilteredDirs, pickerFilteredFiles
  window.Embress.computedUi = {
    navItems() {
      return [
        { key: "dashboard", label: "仪表盘", icon: "bi-speedometer2" },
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
    selectedAiProvider() {
      if (this.aiProviderSelectedId === null || this.aiProviderSelectedId === undefined) {
        return null;
      }
      const key = String(this.aiProviderSelectedId);
      return (this.aiProviders || []).find((p) => String(p.id) === key) || null;
    },
    aiTabOptions() {
      return [
        { value: "bindings", label: "目录绑定", icon: "bi-folder2-open" },
        { value: "custom", label: "命令重命名", icon: "bi-chat-square-text" },
        { value: "organize", label: "智能整理", icon: "bi-magic" },
      ];
    },
    customPlanActionCounts() {
      const counts = { rename: 0, move: 0, mkdir: 0, delete: 0 };
      (this.customPlanItems || []).forEach((item) => {
        if (item && counts[item.action] !== undefined) {
          counts[item.action] += 1;
        }
      });
      return counts;
    },
    customPlanFilterOptions() {
      const counts = this.customPlanActionCounts;
      const total = (this.customPlanItems || []).length;
      const labels = { rename: "重命名", move: "移动", mkdir: "新建目录", delete: "删除" };
      const options = [{ value: "all", label: "全部 " + total }];
      ["rename", "move", "mkdir", "delete"].forEach((action) => {
        if (counts[action] > 0) {
          options.push({ value: action, label: labels[action] + " " + counts[action] });
        }
      });
      return options;
    },
    customPlanShowOptions() {
      const shows = [];
      const seen = {};
      let hasEmpty = false;
      (this.customPlanItems || []).forEach((item) => {
        if (!item) return;
        if (!item.show) {
          hasEmpty = true;
          return;
        }
        if (!seen[item.show]) {
          seen[item.show] = true;
          shows.push(item.show);
        }
      });
      shows.sort((a, b) => a.localeCompare(b, "zh"));
      const options = [{ value: "all", label: "全部剧集" }];
      shows.forEach((show) => options.push({ value: show, label: show }));
      if (hasEmpty) options.push({ value: "__none__", label: "未指定剧集" });
      return options;
    },
    customPlanFilteredItems() {
      const action = this.customPlanFilterAction || "all";
      const show = this.customPlanFilterShow || "all";
      return (this.customPlanItems || []).filter((item) => {
        if (!item) return false;
        if (action !== "all" && item.action !== action) return false;
        if (show === "all") return true;
        if (show === "__none__") return !item.show;
        return item.show === show;
      });
    },
    customApplySummary() {
      const summary = { rename: 0, move: 0, mkdir: 0, delete: 0 };
      const changes = (this.customApplyResult && this.customApplyResult.changes) || [];
      changes.forEach((change) => {
        const type = change && change.type;
        if (!type) return;
        if (type === "move") summary.move += 1;
        else if (type === "dir_create") summary.mkdir += 1;
        else if (type === "file_delete" || type === "nfo_delete") summary.delete += 1;
        else summary.rename += 1;
      });
      return summary;
    },
    customPlanInvalidCount() {
      return (this.customPlanItems || []).filter((item) =>
        this.customPlanItemInvalid(item)
      ).length;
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
