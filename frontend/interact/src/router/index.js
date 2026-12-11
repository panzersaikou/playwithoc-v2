import { createRouter, createWebHistory } from 'vue-router';

// 现有页面组件
import OcHelper from '../components/OC_helper.vue';
import CreateCharacter from '../pages/CreateCharacter.vue';
import ViewMyOC from '../pages/ViewMyOC.vue';
import ExploreOC from '../pages/ExploreOC.vue';
import CreateWorld from '../pages/CreateWorld.vue';  // 新增世界观创建页面
import ViewMyWorld from '../pages/ViewMyWorld.vue';  // 新增查看世界观页面
import CreateStory from '../pages/CreateStory.vue';
import SelectWorld from '@/pages/SelectWorld.vue';
import OCDetail from '@/pages/OCDetail.vue';
import WorldStories from '@/pages/WorldStories.vue';

import EpisodeSetup from "@/pages/EpisodeSetup.vue";
import SubepisodeInit from "@/pages/SubepisodeInit.vue";
import SubepisodeTurns from "@/pages/SubepisodeTurns.vue";
import SubepisodeFinal from "@/pages/SubepisodeFinal.vue";
import DirectorTest from "@/pages/DirectorTest.vue";
import PlayWithOCWorkspace from "@/pages/PlayWithOCWorkspace.vue";

const routes = [
  { path: '/', component: OcHelper },  // 默认展示 OCHelper 组件
  { path: '/create', component: CreateCharacter },  // 创建角色
  { path: '/view', component: ViewMyOC },  // 查看我的 OC
  { path: '/explore', component: ExploreOC },  // OC 探索与社交

  // 新增的世界观页面
  { path: '/create-world', component: CreateWorld },  // 创建世界观
  { path: '/view-world', component: ViewMyWorld },  // 查看世界观
  { path: '/select-world', component: SelectWorld },
  { path: '/create-story', component: CreateStory },
  { path: '/world/:worldName/stories', name: 'WorldStories', component: WorldStories },
  {
    path: '/view/:id',
    component: OCDetail,
  },
  { path: "/episode", component: EpisodeSetup },
  { path: "/subepisode", component: SubepisodeInit },
  { path: "/turns", component: SubepisodeTurns },
  { path: "/final", component: SubepisodeFinal },
  { path: "/director-test", component: DirectorTest },
  { path: "/playwithoc", component: PlayWithOCWorkspace, props: { initialDemoMode: true } },
  { path: "/playwithoc-live", component: PlayWithOCWorkspace, props: { initialDemoMode: false } }
];

const router = createRouter({
  history: createWebHistory(),  // 使用 history 模式
  routes,  // 路由配置
});

export default router;
