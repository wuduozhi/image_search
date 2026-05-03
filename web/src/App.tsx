import { Layout, Menu, theme } from 'antd'
import { Link, Route, Routes, useLocation } from 'react-router-dom'
import AdminPage from './pages/Admin'
import ImagesPage from './pages/Images'
import SearchPage from './pages/Search'

const { Header, Content } = Layout

export default function App() {
  const location = useLocation()
  const {
    token: { colorBgContainer, borderRadiusLG },
  } = theme.useToken()

  const selected = (() => {
    if (location.pathname.startsWith('/images')) return ['/images']
    if (location.pathname.startsWith('/admin')) return ['/admin']
    return ['/']
  })()

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Header style={{ display: 'flex', alignItems: 'center' }}>
        <div style={{ color: '#fff', fontWeight: 600, marginRight: 24 }}>多模态图文搜索</div>
        <Menu
          theme="dark"
          mode="horizontal"
          selectedKeys={selected}
          style={{ flex: 1, minWidth: 0 }}
          items={[
            { key: '/', label: <Link to="/">搜索</Link> },
            { key: '/images', label: <Link to="/images">图片管理</Link> },
            { key: '/admin', label: <Link to="/admin">向量管理</Link> },
          ]}
        />
      </Header>
      <Content style={{ padding: 24 }}>
        <div
          style={{
            background: colorBgContainer,
            borderRadius: borderRadiusLG,
            padding: 24,
            minHeight: 360,
          }}
        >
          <Routes>
            <Route path="/" element={<SearchPage />} />
            <Route path="/images" element={<ImagesPage />} />
            <Route path="/admin" element={<AdminPage />} />
          </Routes>
        </div>
      </Content>
    </Layout>
  )
}
