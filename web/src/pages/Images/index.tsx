import {
  Button,
  Form,
  Input,
  Modal,
  Space,
  Table,
  Tag,
  Typography,
  Upload,
  message,
} from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { useCallback, useEffect, useState } from 'react'
import { api, unwrap, type ApiResp } from '../../api/client'

const { Title, Text } = Typography

type Row = {
  image_id: string
  image_url: string
  title?: string
  caption?: string
  category?: string
  tags?: string[]
  width?: number
  height?: number
  created_at?: number
  status?: number
}

const statusText = (s?: number) => {
  if (s === 1) return '处理中'
  if (s === 2) return '失败'
  return '已索引'
}

export default function ImagesPage() {
  const [loading, setLoading] = useState(false)
  const [rows, setRows] = useState<Row[]>([])
  const [page, setPage] = useState(1)
  const [totalHint, setTotalHint] = useState(0)
  const [category, setCategory] = useState('')
  const [tag, setTag] = useState('')
  const [keyword, setKeyword] = useState('')
  const [selected, setSelected] = useState<React.Key[]>([])
  const [uploadOpen, setUploadOpen] = useState(false)
  const [form] = Form.useForm()
  const [jobId, setJobId] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const { data } = await api.get<ApiResp<{ items: Row[]; page: number; size: number }>>('/api/images', {
        params: { page, size: 50, category: category || undefined, tag: tag || undefined, keyword: keyword || undefined },
      })
      const body = unwrap(data)
      setRows(body.items)
      setTotalHint(body.items.length === 50 ? page * 50 + 1 : (page - 1) * 50 + body.items.length)
    } catch (e: unknown) {
      message.error(e instanceof Error ? e.message : String(e))
    } finally {
      setLoading(false)
    }
  }, [page, category, tag, keyword])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    if (!jobId) return
    const t = setInterval(async () => {
      try {
        const { data } = await api.get<ApiResp<{ status: string; done: number; total: number }>>(
          `/api/batch-jobs/${jobId}`,
        )
        const j = unwrap(data)
        if (j.status?.startsWith('completed')) {
          clearInterval(t)
          setJobId(null)
          message.success('批量任务完成')
          void load()
        }
      } catch {
        clearInterval(t)
      }
    }, 1000)
    return () => clearInterval(t)
  }, [jobId, load])

  const columns: ColumnsType<Row> = [
    {
      title: '缩略图',
      dataIndex: 'image_url',
      width: 96,
      render: (u: string) => (u ? <img src={u} alt="" style={{ width: 72, height: 72, objectFit: 'cover' }} /> : null),
    },
    { title: '标题', dataIndex: 'title', ellipsis: true },
    { title: '分类', dataIndex: 'category', width: 100 },
    {
      title: '标签',
      dataIndex: 'tags',
      render: (tags: string[]) =>
        (tags || []).slice(0, 5).map((t) => (
          <Tag key={t}>{t}</Tag>
        )),
    },
    {
      title: '尺寸',
      key: 'wh',
      width: 110,
      render: (_, r) => `${r.width ?? '-'}×${r.height ?? '-'}`,
    },
    {
      title: '上传时间',
      dataIndex: 'created_at',
      width: 160,
      render: (v: number) => (v ? new Date(v * 1000).toLocaleString() : ''),
    },
    { title: '向量状态', dataIndex: 'status', width: 100, render: (s) => statusText(s) },
    {
      title: '操作',
      key: 'op',
      width: 160,
      render: (_, r) => (
        <Space>
          <Button
            type="link"
            danger
            size="small"
            onClick={() => {
              Modal.confirm({
                title: '确认删除？',
                onOk: async () => {
                  await api.delete(`/api/images/${r.image_id}`)
                  message.success('已删除')
                  void load()
                },
              })
            }}
          >
            删除
          </Button>
        </Space>
      ),
    },
  ]

  const submitUpload = async () => {
    const v = await form.validateFields()
    const fd = new FormData()
    const fl = v.file as { originFileObj?: File }[] | undefined
    const f = fl?.[0]?.originFileObj
    if (!f) {
      message.warning('请选择文件')
      return
    }
    fd.append('file', f)
    fd.append('title', v.title || '')
    fd.append('category', v.category || 'default')
    fd.append('caption', v.caption || '')
    fd.append('tags', JSON.stringify(v.tags ? v.tags.split(',').map((s: string) => s.trim()).filter(Boolean) : []))
    try {
      const { data } = await api.post<ApiResp<{ image_id: string }>>('/api/images', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      unwrap(data)
      message.success('上传成功')
      setUploadOpen(false)
      form.resetFields()
      void load()
    } catch (e: unknown) {
      message.error(e instanceof Error ? e.message : String(e))
    }
  }

  const batchUpload = async (fileList: File[]) => {
    const fd = new FormData()
    fileList.slice(0, 50).forEach((f) => fd.append('files', f))
    try {
      const { data } = await api.post<ApiResp<{ job_id: string }>>('/api/images:batch', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      const res = unwrap(data)
      setJobId(res.job_id)
      message.info('批量任务已启动')
    } catch (e: unknown) {
      message.error(e instanceof Error ? e.message : String(e))
    }
  }

  const bulkDelete = async () => {
    if (!selected.length) return
    try {
      const { data } = await api.post<ApiResp<{ deleted: number }>>('/api/images:bulkDelete', { ids: selected })
      unwrap(data)
      message.success('已批量删除')
      setSelected([])
      void load()
    } catch (e: unknown) {
      message.error(e instanceof Error ? e.message : String(e))
    }
  }

  const exportData = (fmt: 'json' | 'csv') => {
    const q = new URLSearchParams({ fmt })
    if (category) q.set('category', category)
    if (tag) q.set('tag', tag)
    if (keyword) q.set('keyword', keyword)
    window.open(`/api/images/export?${q.toString()}`, '_blank')
  }

  return (
    <div>
      <Title level={3}>图片管理</Title>
      <Space wrap style={{ marginBottom: 16 }}>
        <Input placeholder="分类" value={category} onChange={(e) => setCategory(e.target.value)} style={{ width: 120 }} />
        <Input placeholder="标签" value={tag} onChange={(e) => setTag(e.target.value)} style={{ width: 120 }} />
        <Input placeholder="关键词（标题/说明）" value={keyword} onChange={(e) => setKeyword(e.target.value)} style={{ width: 220 }} />
        <Button onClick={() => { setPage(1); void load() }}>筛选</Button>
        <Button type="primary" onClick={() => setUploadOpen(true)}>
          上传
        </Button>
        <Upload multiple beforeUpload={() => false} showUploadList={false} onChange={(info) => {
          const files = info.fileList.map((x) => x.originFileObj as File).filter(Boolean)
          if (files.length) void batchUpload(files)
        }}>
          <Button>批量上传</Button>
        </Upload>
        <Button danger disabled={!selected.length} onClick={bulkDelete}>
          批量删除
        </Button>
        <Button onClick={() => exportData('json')}>导出 JSON</Button>
        <Button onClick={() => exportData('csv')}>导出 CSV</Button>
      </Space>
      {jobId ? <Text type="warning">批量任务进行中: {jobId}</Text> : null}
      <Table
        rowKey="image_id"
        loading={loading}
        columns={columns}
        dataSource={rows}
        rowSelection={{ selectedRowKeys: selected, onChange: setSelected }}
        pagination={{
          current: page,
          pageSize: 50,
          onChange: (p) => setPage(p),
          showSizeChanger: false,
          total: totalHint,
        }}
        locale={{
          emptyText: (
            <Space direction="vertical">
              <Text>暂无数据（或 Milvus 未连接）</Text>
              <Button type="primary" onClick={() => setUploadOpen(true)}>
                上传第一张图
              </Button>
            </Space>
          ),
        }}
      />

      <Modal title="上传图片" open={uploadOpen} onCancel={() => setUploadOpen(false)} onOk={submitUpload} destroyOnClose>
        <Form form={form} layout="vertical">
          <Form.Item
            name="file"
            label="文件"
            valuePropName="fileList"
            getValueFromEvent={(e) => e?.fileList}
            rules={[{ required: true, message: '请选择文件' }]}
          >
            <Upload maxCount={1} beforeUpload={() => false}>
              <Button>选择图片</Button>
            </Upload>
          </Form.Item>
          <Form.Item name="title" label="标题">
            <Input />
          </Form.Item>
          <Form.Item name="category" label="分类" initialValue="default">
            <Input />
          </Form.Item>
          <Form.Item name="caption" label="说明">
            <Input.TextArea rows={3} />
          </Form.Item>
          <Form.Item name="tags" label="标签（逗号分隔）">
            <Input />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}
