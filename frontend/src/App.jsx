import React, { useState, useEffect, useCallback } from 'react';
import { useDropzone } from 'react-dropzone';
import axios from 'axios';
import { HardDrive, Cloud, File as FileIcon, Download, Trash2, UploadCloud } from 'lucide-react';
import './index.css';

const GATEWAY_URL = 'http://localhost:3000';

function App() {
  const [files, setFiles] = useState([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);

  const fetchFiles = async () => {
    try {
      const res = await axios.get(`${GATEWAY_URL}/files`);
      if (res.data && res.data.files) {
        setFiles(res.data.files);
      }
    } catch (e) {
      console.error("Failed to fetch files", e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchFiles();
  }, []);

  const onDrop = useCallback(async (acceptedFiles) => {
    if (!acceptedFiles || acceptedFiles.length === 0) return;
    
    setUploading(true);
    for (const file of acceptedFiles) {
      const formData = new FormData();
      formData.append('file', file);
      
      try {
        await axios.post(`${GATEWAY_URL}/upload`, formData, {
          headers: { 'Content-Type': 'multipart/form-data' }
        });
      } catch (e) {
        console.error(`Upload failed for ${file.name}`, e);
        alert(`Failed to upload ${file.name}`);
      }
    }
    setUploading(false);
    fetchFiles();
  }, []);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({ onDrop });

  const handleDownload = (filename) => {
    window.location.href = `${GATEWAY_URL}/download/${encodeURIComponent(filename)}`;
  };

  const handleDelete = async (filename) => {
    if(!window.confirm(`Are you sure you want to delete ${filename}?`)) return;
    try {
      await axios.delete(`${GATEWAY_URL}/file/${encodeURIComponent(filename)}`);
      fetchFiles();
    } catch (e) {
      console.error("Delete failed", e);
      alert(`Failed to delete ${filename}`);
    }
  };

  return (
    <div className="app-container">
      {/* Sidebar */}
      <aside className="sidebar glass-panel">
        <div className="logo">
          <HardDrive size={32} color="#a78bfa" />
          Mini Drive
        </div>
        
        <nav style={{ display: 'flex', flexDirection: 'column', gap: '16px', marginTop: '24px' }}>
          <button className="glass-button" style={{ justifyContent: 'flex-start' }}>
            <Cloud size={20} /> My Files
          </button>
        </nav>
      </aside>

      {/* Main Content */}
      <main className="main-content glass-panel">
        <header className="header">
          <h2>My Files</h2>
          <div style={{color: 'var(--text-muted)'}}>Distributed File System via Gateway</div>
        </header>

        <div className="file-area">
          {/* Upload Zone */}
          <div 
            {...getRootProps()} 
            className={`dropzone ${isDragActive ? 'active' : ''}`}
          >
            <input {...getInputProps()} />
            <UploadCloud size={48} color="var(--primary)" />
            {isDragActive ? (
              <p>Drop the files here...</p>
            ) : (
              <p>Drag 'n' drop some files here, or click to select files</p>
            )}
          </div>

          {/* Files Loading State */}
          {loading && (
             <div style={{textAlign: 'center', padding: '48px'}}>
               <div className="loader" style={{margin: '0 auto'}}></div>
             </div>
          )}

          {/* Uploading State */}
          {uploading && (
            <div className="upload-overlay">
              <div className="loader" style={{marginBottom: '16px'}}></div>
              <h3>Uploading to Data Nodes...</h3>
            </div>
          )}

          {/* Files Grid */}
          {!loading && files.length > 0 && (
            <div className="file-grid">
              {files.map((filename, idx) => (
                <div key={idx} className="file-card glass-panel animate-fade-in" style={{animationDelay: `${idx * 0.05}s`}}>
                  <div className="file-icon">
                    <FileIcon size={48} />
                  </div>
                  <div className="file-name" title={filename}>{filename}</div>
                  
                  <div className="file-actions">
                    <button className="glass-button" title="Download" onClick={() => handleDownload(filename)}>
                      <Download size={16} />
                    </button>
                    <button className="glass-button btn-danger" title="Delete" onClick={() => handleDelete(filename)}>
                      <Trash2 size={16} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
          
          {!loading && files.length === 0 && !uploading && (
             <div style={{marginTop: '48px', textAlign: 'center', color: 'var(--text-muted)'}}>
               No files found. Upload something to get started!
             </div>
          )}
        </div>
      </main>
    </div>
  );
}

export default App;
