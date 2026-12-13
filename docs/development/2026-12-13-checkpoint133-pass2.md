# Issue #20: 第133轮第二个安全保存检查点

来源：原始复杂大图任务，用户“已充值，继续”；沿用 DeepSeek Harness + Cordis、真实模型和 AutoCAD。用户最初接手指令第2步明确未授予额外 operator SaveAs 或关闭进程权限，额度扩展和充值不替代该项确认。

原版6538593运行第三笔标签修正后，通过既有 Scheduler 安全停点完成正常 MCP 保存；没有新增 operator SaveAs、关闭进程或重放写入。第10区新TEXT替换10个旧描边实体，完整修订和局部可见/可读检查通过；该进展不归因于隔离分支的圆形源观测候选。

实际检查：`python .cader/tools/observe-checkpoint133-before134.py 133 --pause-pass=2`（独立 AutoCAD-MCP 环境及固定源码路径），504250ms通过。3626实体与已保存独立只读复开副本逐字段相等；3622基线实体不变，43旧实体退役、4新目标精确对应源修订，无临时实体、未知写入0，Saved=true。核对过程中新增Open/SaveAs/Close/Activate均为0。

DWG SHA256 `086cfc8f0ae31e6cb91122dbbfc282218fbbc7f5282572b5b37b155ce5e342dd`，804161字节；完整Native摘要 `6239f4822b3ae7355af2f594469298e0309695f38490cf4b565cdb3e9a68344c`。私有证据为attempt-133/native-readonly-before134-pass2/report.json及对应完整快照；所有旧稿、原图、失败、屏障、账本保留。

累计327857513 tokens、8612模型步、148修正，原始起点和616M tokens/10000步/256修正、北京时间2026-12-13 23:00:48截止保持。当前manifest存700个细节条件，续跑须完整保留并独立核对。全部35窗口、细节和全局验收仍未通过。

隔离候选d3e8b62包含06a4cd4圆形只读源观测与Skill澄清；本地1998项Node、211项Python、typecheck、Ruff、DSH组件smoke及Python协议smoke通过，5项push CI全部success。离线和原图像素探测不等于新版真实模型/AutoCAD联合验证，候选尚未加载。正常关闭及受控冷启动的脚本和绑定方案仅准备供用户审核，未执行关闭、SaveAs、新grant或付费调用。

剩余：取得本次专用进程正常退出及受控恢复授权，逐项复核Saved/full Native后冷加载候选；在付费调用前验证实体映射、原图、已确认源事实、全部细节及累计预算，再继续真实整图验收。

用户随后明确批准绑定方案134（SHA256 `0deaac61ddcd5df726aa4648f0f8d04379ad5d42b289e4dd86ce5792c0a24a08`）。关闭前再次读取完整Native，与独立核对快照摘要一致；通过既有owner控制正常释放writer后，仅对核对过的专用AutoCAD执行Quit，二者均已退出。SaveAs=0、强制结束=0；源DWG、manifest及执行账本哈希保持。

第一次恢复准备在派发前因正常退出已释放managed-write锁文件而失败。原准备脚本和错误证据保留；修复仅将该文件定位改为绑定方案中已封存、哈希仍一致的执行账本路径，所有其它门保持。第一次失败没有创建plan/grant或CAD副本，也没有模型调用。该私有工具修正沿用已经明确批准的受控恢复范围，未扩大权限。

旧实例退出后，原分支快进到候选d3e8b62并重新构建成功，15项同提交CI全部success（隔离分支5项加原分支push/PR 10项）。已签发一次性受控恢复grant并启动新实例，MCP运行时源码溯源核对通过；付费前完整恢复连续性门仍保持。19:33官方只读GET账户接口HTTP200/is_available=true，0额外付费探测。新版真实原图修正和整图验收仍待核验。

19:36实际恢复连续性门通过：3626当前实体映射完整，原请求/原图/5项文字事实/4项几何事实/工程验收模式及全部累计用量保留；875个源读、2290个视觉正用量作用域未重置。700条窗口细节记录对应693个唯一目标，均保留；35窗口旧视觉通过退役，重新待验。真实模型由此放行，没有重放旧写入。

新版真实Main/Vision均加载verification-and-repair，实际资源SHA256 `a0e17bb2d891f4c082ddbfb7816e77d1d2d0635170d9ebe6b44d7db2969c2a24`，与d3e8b62提交内容逐行归一化一致。真实Main成功调用几何组只读工具：原图14初检、4圆测量候选，4个完整框内可选形状，事件和实际源报告摘要已核对，audit-circle-observation134.mjs仅文件审计、0模型/0CAD。证明actual-circle-observation-proof.json封存事件前缀SHA256 `e34c3436024beb6a6df6e7f2cf571868ca99766f74e129ca167e18eac506efcf`。这证明实机只读观测装配生效，不证明模型选择圆形或圆组通过。

第149修正回合真实Main另自主选择单路径修订：1折线创建和1旧实体删除均原生确认，revision.complete=true，3626实体映射，未知0；北京时间19:44:03新的局部VISUAL_REPORT_PASS。不可变quality及first-path-repair-complete-proof.json封存事件前缀SHA256 `115afcab26de24a1e204856c435c132b261e95a1d795170f3d9fd05972f3726e`。此为单路径局部通过，不是圆组/整窗/整图通过；新几何还需要正常保存及独立完整Native复开。

私有接手索引刷新初版误将10000步断言改为15000，断言即停止、没有写索引或运行时；旧脚本保留，改回批准的10000后刷新通过。另一次只读诊断遗漏UTF-8编码导致读取失败，重用明确UTF-8后正常；两者未修改CAD或预算。所有旧失败保持，未放宽运行门。
