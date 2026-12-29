(function () {
  window.Embress = window.Embress || {};

  // recordTypeStats, seasonStats, groupedRecordsByType, groupedRecordsBySeason, groupedRecords, filteredRecords
  window.Embress.computedRecords = {
    recordTypeStats() {
      const stats = {};
      this.selectedShowRecords.forEach((record) => {
        stats[record.type] = (stats[record.type] || 0) + 1;
      });
      const orderedStats = {};
      this.typeOrder.forEach((type) => {
        if (stats[type]) {
          orderedStats[type] = stats[type];
        }
      });
      return orderedStats;
    },
    seasonStats() {
      const stats = {};
      this.selectedShowRecords.forEach((record) => {
        const seasonName = record.season_name || "未知季度";
        stats[seasonName] = (stats[seasonName] || 0) + 1;
      });
      const sortedStats = {};
      Object.keys(stats)
        .sort((a, b) => {
          // 自定义排序逻辑
          return this.compareSeasonNames(a, b);
        })
        .forEach((season) => {
          sortedStats[season] = stats[season];
        });

      return sortedStats;
    },
    groupedRecordsByType() {
      const groups = {};
      this.selectedShowRecords.forEach((record) => {
        if (!groups[record.type]) {
          groups[record.type] = [];
        }
        groups[record.type].push(record);
      });

      // 按时间排序每个分组
      Object.keys(groups).forEach((type) => {
        groups[type].sort(
          (a, b) => new Date(b.timestamp) - new Date(a.timestamp)
        );
      });

      const orderedGroups = {};
      this.typeOrder.forEach((type) => {
        if (groups[type]) {
          orderedGroups[type] = groups[type];
        }
      });

      return orderedGroups;
    },
    groupedRecordsBySeason() {
      const groups = {};
      this.selectedShowRecords.forEach((record) => {
        const seasonName = record.season_name || "未知季度";
        if (!groups[seasonName]) {
          groups[seasonName] = [];
        }
        groups[seasonName].push(record);
      });

      // 按时间排序每个分组
      Object.keys(groups).forEach((season) => {
        groups[season].sort(
          (a, b) => new Date(b.timestamp) - new Date(a.timestamp)
        );
      });
      const sortedGroups = {};
      Object.keys(groups)
        .sort((a, b) => {
          return this.compareSeasonNames(a, b);
        })
        .forEach((season) => {
          sortedGroups[season] = groups[season];
        });

      return sortedGroups;
    },
    groupedRecords() {
      if (this.groupBy === "season") {
        return this.groupedRecordsBySeason;
      } else {
        return this.groupedRecordsByType;
      }
    },
    filteredRecords() {
      if (this.selectedTypeFilter === "all") {
        return this.selectedShowRecords;
      }
      if (this.groupBy === "season") {
        return this.selectedShowRecords.filter(
          (record) => record.season_name === this.selectedTypeFilter
        );
      } else {
        return this.selectedShowRecords.filter(
          (record) => record.type === this.selectedTypeFilter
        );
      }
    },
    groupByOptions() {
      return [
        { value: "type", label: "按类型", icon: "bi-tags" },
        { value: "season", label: "按季度", icon: "bi-collection" },
      ];
    },
    typeFilterOptions() {
      const options = [
        { value: "all", label: `全部 (${this.selectedShowRecords.length})` },
      ];
      Object.keys(this.recordTypeStats).forEach((type) => {
        options.push({
          value: type,
          label: `${this.getTypeLabel(type)} (${this.recordTypeStats[type]})`,
        });
      });
      return options;
    },
    seasonFilterOptions() {
      const options = [
        { value: "all", label: `全部 (${this.selectedShowRecords.length})` },
      ];
      Object.keys(this.seasonStats).forEach((season) => {
        options.push({
          value: season,
          label: `${season} (${this.seasonStats[season]})`,
        });
      });
      return options;
    },
    activeFilterOptions() {
      return this.groupBy === "season"
        ? this.seasonFilterOptions
        : this.typeFilterOptions;
    },
  };
})();
