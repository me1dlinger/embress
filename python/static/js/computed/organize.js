(function () {
  window.Embress = window.Embress || {};

  // organizeCachedCount, organizeRecordsActiveCount, organizeResultIsRun, organizeUnprocessedItems, organizeRunId, organizeRecordsScoped, organizeRecordGroups
  window.Embress.computedOrganize = {
    organizeCachedCount() {
      return this.organizeLoose.filter((item) => item && item.cached).length;
    },
    organizeRecordsActiveCount() {
      return this.organizeRecords.filter((record) => !record.rollback).length;
    },
    organizeResultIsRun() {
      if (!this.organizeResult) return false;
      return (
        this.organizeResult.scan_type === "organize" ||
        (this.organizeResult.milestones || []).length > 0
      );
    },
    organizeUnprocessedItems() {
      const result = this.organizeResult;
      if (!result || !this.organizeResultIsRun) return [];
      return (result.items || []).filter((item) => item && item.status !== "success");
    },
    organizeRunId() {
      const result = this.organizeResult;
      if (!result || !result.run_id) return null;
      return result.run_id;
    },
    organizeRecordsScoped() {
      const result = this.organizeResult;
      if (!result) return false;
      return (result.items || []).length > 0 || !!result.path;
    },
    organizeRecordGroups() {
      const groups = {};
      this.organizeRecords.forEach((record) => {
        const showKey = `${record.media_type || "未分类"} · ${record.show_name || "未分类"}`;
        if (!groups[showKey]) {
          groups[showKey] = {
            media_type: record.media_type,
            show_name: record.show_name,
            seasons: {},
            total: 0,
            active: 0,
          };
        }
        const group = groups[showKey];
        const seasonKey = record.season_name || "未知季度";
        if (!group.seasons[seasonKey]) {
          group.seasons[seasonKey] = {
            season_name: record.season_name,
            records: [],
            active: 0,
          };
        }
        const season = group.seasons[seasonKey];
        season.records.push(record);
        group.total += 1;
        if (!record.rollback) {
          group.active += 1;
          season.active += 1;
        }
      });
      return groups;
    },
  };
})();
