/* Understat 可达性哨兵接入验收报告 · 图表逻辑
   图3：近期各批次新增测试用例数（横向条形图，哨兵高亮）
   Mermaid 初始化（图1 四态判定流程 / 图2 三层架构接入） */
(function () {
  "use strict";

  var rootStyle = getComputedStyle(document.documentElement);
  function cssVar(name, fallback) {
    var v = rootStyle.getPropertyValue(name).trim();
    return v || fallback;
  }

  var ACCENT = cssVar("--accent", "#0e7490");
  var ACCENT2 = cssVar("--accent2", "#b45309");
  var INK = cssVar("--ink", "#16232e");
  var MUTED = cssVar("--muted", "#5b6b7a");
  var RULE = cssVar("--rule", "#dde5ea");
  var BG2 = cssVar("--bg2", "#ffffff");

  /* ---- Mermaid 图（图1 / 图2） ---- */
  if (window.mermaid) {
    mermaid.initialize({
      startOnLoad: true,
      theme: "neutral",
      securityLevel: "loose",
      useMaxWidth: false,
      flowchart: { useMaxWidth: false }
    });
  }

  /* ---- 图3：近期各批次新增测试用例数 ---- */
  if (window.echarts) {
    var el = document.getElementById("chart-baseline");
    if (el) {
      // 降序排列（reverse 后底部→顶部渲染，最大值在最上方）
      var rows = [
        ["推送服务", 74, false],
        ["市场赔率融合", 12, false],
        ["P2 第二统计源", 12, false],
        ["Dixon-Coles 低分修正", 11, false],
        ["P2 可观测性", 9, false],
        ["赔率回补", 9, false],
        ["权限矩阵", 8, false],
        ["RPS 指标", 7, false],
        ["三类赔率集成", 6, false],
        ["Understat 哨兵（本期交付）", 6, true],
        ["P3 环境特征入训练", 5, false],
        ["walk-forward 前视修复", 5, false],
        ["伤停加权", 2, false],
        ["P3 滚动折数记账", 2, false]
      ].reverse();

      var chart = echarts.init(el, null, { renderer: "svg" });
      chart.setOption({
        animation: false,
        backgroundColor: "transparent",
        grid: { left: 8, right: 48, top: 12, bottom: 6, containLabel: true },
        tooltip: {
          trigger: "axis",
          axisPointer: { type: "shadow" },
          appendToBody: true,
          backgroundColor: BG2,
          borderColor: RULE,
          borderWidth: 1,
          padding: [8, 12],
          textStyle: { color: INK, fontSize: 12 },
          formatter: function (params) {
            var p = params[0];
            return p.name + "：" + p.value + " 项";
          }
        },
        xAxis: {
          type: "value",
          name: "新增用例数",
          nameTextStyle: { color: MUTED, fontSize: 11 },
          axisLine: { show: true, lineStyle: { color: RULE } },
          axisTick: { show: false },
          axisLabel: { color: MUTED },
          splitLine: { show: true, lineStyle: { color: RULE, type: "dashed" } }
        },
        yAxis: {
          type: "category",
          data: rows.map(function (r) { return r[0]; }),
          axisLine: { show: true, lineStyle: { color: RULE } },
          axisTick: { show: false },
          axisLabel: { color: INK, fontSize: 12, interval: 0 }
        },
        series: [
          {
            name: "新增测试用例数",
            type: "bar",
            barMaxWidth: 18,
            itemStyle: { borderRadius: [0, 4, 4, 0] },
            label: {
              show: true,
              position: "right",
              color: MUTED,
              fontSize: 11,
              fontFamily: "JetBrainsMono, monospace"
            },
            data: rows.map(function (r) {
              return {
                value: r[1],
                name: r[0],
                itemStyle: { color: r[2] ? ACCENT2 : ACCENT }
              };
            })
          }
        ]
      });

      window.addEventListener("resize", function () {
        chart.resize();
      });
    }
  }
})();
