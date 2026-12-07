import { createRouter } from '@ionic/vue-router'
import { createWebHashHistory, type RouteRecordRaw } from 'vue-router'
import AllStripsView from '../views/AllStripsView.vue'
import HomeView from '../views/HomeView.vue'
import StripView from '../views/StripView.vue'

const routes: RouteRecordRaw[] = [
  { path: '/', component: HomeView },
  { path: '/strip/:id', component: StripView },
  { path: '/all', component: AllStripsView },
  { path: '/:unknown(.*)*', redirect: '/' },
]

export default createRouter({
  history: createWebHashHistory(import.meta.env.BASE_URL),
  routes,
})
