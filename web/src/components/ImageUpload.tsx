import { InboxOutlined } from '@ant-design/icons'
import type { UploadFile, UploadProps } from 'antd/es/upload'
import { Upload } from 'antd'

const { Dragger } = Upload

type Props = {
  accept?: string
  multiple?: boolean
  fileList: File[]
  onChange: (files: File[]) => void
}

export function ImageUpload({
  accept = 'image/png,image/jpeg,image/webp,image/gif',
  multiple = false,
  fileList,
  onChange,
}: Props) {
  const props: UploadProps = {
    name: 'file',
    multiple,
    accept,
    fileList: fileList.map((f, i): UploadFile => ({
      uid: `${i}-${f.name}`,
      name: f.name,
      status: 'done',
      originFileObj: f as UploadFile['originFileObj'],
    })),
    beforeUpload: (file) => {
      if (multiple) {
        onChange([...fileList, file])
      } else {
        onChange([file])
      }
      return false
    },
    onRemove: (file) => {
      const name = file.name
      onChange(fileList.filter((f) => f.name !== name))
    },
  }
  return (
    <Dragger {...props}>
      <p className="ant-upload-drag-icon">
        <InboxOutlined />
      </p>
      <p className="ant-upload-text">点击或拖拽图片到此处</p>
      <p className="ant-upload-hint">支持 PNG / JPEG / WebP / GIF</p>
    </Dragger>
  )
}
