(function () {
  var E = window.Embress || {};

  var computed = Object.assign(
    {},
    E.computedUi,
    E.computedRecords,
    E.computedOrganize,
    E.computedHistory
  );

  var methods = Object.assign(
    {},
    E.methodsCore,
    E.methodsNavTheme,
    E.methodsPicker,
    E.methodsScan,
    E.methodsWhitelist,
    E.methodsAi,
    E.methodsOrganize,
    E.methodsHistory,
    E.methodsRecords,
    E.methodsLogs,
    E.methodsRegex
  );

  new Vue({
    delimiters: ["[[", "]]"],
    el: "#app",
    data: E.data,
    mounted: E.lifecycle.mounted,
    beforeDestroy: E.lifecycle.beforeDestroy,
    watch: E.watch,
    computed: computed,
    methods: methods,
  });
})();
