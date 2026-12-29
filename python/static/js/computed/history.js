(function () {
  window.Embress = window.Embress || {};

  // scanDetailChangeList, scanDetailHasEffectiveCounts, scanDetailGroups
  window.Embress.computedHistory = {
    scanDetailChangeList() {
      const record = this.scanDetailRecord;
      if (!record || !Array.isArray(record.changes)) return null;
      return record.changes;
    },
    scanDetailHasEffectiveCounts() {
      const record = this.scanDetailRecord;
      if (!record) return false;
      return [
        "renamed",
        "renamed_subtitle",
        "renamed_audio",
        "renamed_picture",
        "deleted_nfo",
      ].some((key) => (record[key] || 0) > 0);
    },
    scanDetailRollbackItems() {
      const record = this.scanDetailRecord;
      if (
        !record ||
        record.status === "error" ||
        record.scan_type === "rollback" ||
        record.scan_type === "organize"
      ) {
        return [];
      }
      const list = this.scanDetailChangeList;
      if (!Array.isArray(list)) return [];
      const rollbackable = {
        rename: 1,
        subtitle_rename: 1,
        audio_rename: 1,
        picture_rename: 1,
      };
      return list.filter(
        (change) =>
          change && change.status === "success" && rollbackable[change.type]
      );
    },
    scanDetailNfoCount() {
      const list = this.scanDetailChangeList;
      if (!Array.isArray(list)) return 0;
      return list.filter(
        (change) =>
          change && change.status === "success" && change.type === "nfo_delete"
      ).length;
    },
    scanDetailUnrenamedFiles() {
      const record = this.scanDetailRecord;
      if (!record || !Array.isArray(record.unrenamed_files)) return [];
      return record.unrenamed_files.map((file) => {
        const parts = String(file.path || "").replace(/\\/g, "/").split("/");
        const name = file.file_name || parts.pop() || file.path || "";
        return {
          path: file.path || "",
          file_name: name,
          file_directory:
            file.file_directory ||
            (parts.length ? parts.join("/") : ""),
        };
      });
    },
    scanDetailGroups() {
      const groups = {};
      const changes = this.scanDetailChangeList || [];
      changes.forEach((change) => {
        const showKey = `${change.media_type ? change.media_type + " · " : ""}${change.show_name || "其他"}`;
        const seasonKey = change.season_name || "未分类";
        if (!groups[showKey]) {
          groups[showKey] = {
            showKey: showKey,
            media_type: change.media_type,
            show_name: change.show_name || "其他",
            seasons: {},
            total: 0,
          };
        }
        if (!groups[showKey].seasons[seasonKey]) {
          groups[showKey].seasons[seasonKey] = {
            seasonKey: seasonKey,
            records: [],
          };
        }
        groups[showKey].seasons[seasonKey].records.push(change);
        groups[showKey].total += 1;
      });
      return groups;
    },
  };
})();