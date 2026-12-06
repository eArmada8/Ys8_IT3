# Tool to manipulate Ys VIII models in it3 format.  Dumps meshes, textures and metadata for
# import into Blender.  Based on TwnKey's dumper (github/TwnKey/YsVIII_model_dump).
# Usage:  Run by itself without commandline arguments and it will read only the mesh section of
# every model it finds in the folder and output fmt / ib / vb files.
#
# For command line options, run:
# /path/to/python3 ys8_it3_export_assets.py --help
#
# Requires numpy and pyquaternion.
# These can be installed by:
# /path/to/python3 -m pip install numpy pyquaternion
#
# Requires lib_falcompress.py and lib_fmtibvb.py, put in the same directory
#
# GitHub eArmada8/Ys8_IT3

try:
    import struct, math, numpy, base64, io, json, os, sys, glob
    from itertools import chain
    from pyquaternion import Quaternion
    from lib_falcompress import *
    from lib_fmtibvb import *
except ModuleNotFoundError as e:
    print("Python module missing! {}".format(e.msg))
    input("Press Enter to abort.")
    raise   

# This script outputs non-empty vgmaps by default, change the following line to True to change
complete_vgmaps_default = True

def make_fmt(mask, game_version = 1):
    fmt = {'stride': '0', 'topology': 'trianglelist', 'format':\
        "DXGI_FORMAT_R{0}_UINT".format([16,32][game_version-1]), 'elements': []}
    element_id, stride = 0, 0
    semantic_index = {'COLOR': 0, 'TEXCOORD': 0, 'UNKNOWN': 0} # Counters for multiple indicies
    attr_stride = [16, 16, 16, 16, 4, 4, 4, 4, 16, 16, 16, 16, 4, 4, 4, 4, 12, 12, 8, 8]
    elements = []
    for i in range(20):
        if mask & 1 << i:
            # I think order matters in this dict, so we will define the entire structure with default values
            element = {'id': '{0}'.format(element_id), 'SemanticName': '', 'SemanticIndex': '0',\
                'Format': '', 'InputSlot': '0', 'AlignedByteOffset': '',\
                'InputSlotClass': 'per-vertex', 'InstanceDataStepRate': '0'}
            if i == 0:
                element['SemanticName'] = 'POSITION'
                element['Format'] = 'R32G32B32A32_FLOAT'
            elif i == 4:
                element['SemanticName'] = 'NORMAL'
                element['Format'] = 'R8G8B8A8_SNORM'
            elif i == 5:
                element['SemanticName'] = 'TANGENT'
                element['Format'] = 'R8G8B8A8_SNORM'
            elif i in [6,7]:
                element['SemanticName'] = 'COLOR'
                element['SemanticIndex'] = str(semantic_index['COLOR'])
                element['Format'] = 'R8G8B8A8_UNORM'
                semantic_index['COLOR'] += 1
            elif i in [8,9,10]:
                element['SemanticName'] = 'TEXCOORD'
                element['SemanticIndex'] = str(semantic_index['TEXCOORD'])
                element['Format'] = 'R32G32B32A32_FLOAT' #Actually R32G32 but Blender can ignore the padding
                semantic_index['TEXCOORD'] += 1
            elif i == 12:
                element['SemanticName'] = 'BLENDWEIGHT'
                element['Format'] = 'R8G8B8A8_UNORM'
            elif i == 14:
                element['SemanticName'] = 'BLENDINDICES'
                element['Format'] = 'R8G8B8A8_UINT'
            elif i == 16:
                element['SemanticName'] = 'POSITION'
                element['Format'] = 'R32G32B32_FLOAT'
            elif i in [18,19]:
                element['SemanticName'] = 'TEXCOORD'
                element['SemanticIndex'] = str(semantic_index['TEXCOORD'])
                element['Format'] = 'R32G32_FLOAT'
                semantic_index['TEXCOORD'] += 1
            else:
                element['SemanticName'] = 'UNKNOWN'
                element['SemanticIndex'] = str(semantic_index['UNKNOWN'])
                if 1<<i & 0xF0F0:
                    element['Format'] = 'R8G8B8A8_UINT'
                elif 1<<i & 0x30000:
                    element['Format'] = 'R32G32B32_FLOAT'
                else:
                    element['Format'] = 'R32G32B32A32_UINT'
                semantic_index['UNKNOWN'] += 1
            element['AlignedByteOffset'] = str(stride)
            stride += attr_stride[i]
            element_id += 1
            elements.append(element)
    fmt['stride'] = str(stride)
    fmt['elements'] = elements
    return(fmt)

def make_88_fmt():
    return({'stride': '88', 'topology': 'trianglelist', 'format': 'DXGI_FORMAT_R32_UINT',\
        'elements': [{'id': '0', 'SemanticName': 'POSITION', 'SemanticIndex': '0',\
        'Format': 'R32G32B32A32_FLOAT', 'InputSlot': '0', 'AlignedByteOffset': '0',\
        'InputSlotClass': 'per-vertex', 'InstanceDataStepRate': '0'}, {'id': '1',\
        'SemanticName': 'UNKNOWN', 'SemanticIndex': '0',\
        'Format': 'R32G32B32A32_FLOAT', 'InputSlot': '0', 'AlignedByteOffset': '16',\
        'InputSlotClass': 'per-vertex', 'InstanceDataStepRate': '0'}, {'id': '2',\
        'SemanticName': 'NORMAL', 'SemanticIndex': '0', 'Format': 'R8G8B8A8_SNORM',\
        'InputSlot': '0', 'AlignedByteOffset': '32', 'InputSlotClass': 'per-vertex',\
        'InstanceDataStepRate': '0'}, {'id': '3',\
        'SemanticName': 'UNKNOWN', 'SemanticIndex': '1', 'Format': 'R8G8B8A8_SNORM',\
        'InputSlot': '0', 'AlignedByteOffset': '36', 'InputSlotClass': 'per-vertex',\
        'InstanceDataStepRate': '0'}, {'id': '4', 'SemanticName': 'COLOR', 'SemanticIndex': '0',\
        'Format': 'R8G8B8A8_UNORM', 'InputSlot': '0', 'AlignedByteOffset': '40',\
        'InputSlotClass': 'per-vertex', 'InstanceDataStepRate': '0'}, {'id': '5',\
        'SemanticName': 'COLOR', 'SemanticIndex': '1', 'Format': 'R8G8B8A8_UNORM',\
        'InputSlot': '0', 'AlignedByteOffset': '44', 'InputSlotClass': 'per-vertex',\
        'InstanceDataStepRate': '0'}, {'id': '6', 'SemanticName': 'TEXCOORD',\
        'SemanticIndex': '0', 'Format': 'R32G32B32A32_FLOAT', 'InputSlot': '0',\
        'AlignedByteOffset': '48', 'InputSlotClass': 'per-vertex',\
        'InstanceDataStepRate': '0'}, {'id': '7', 'SemanticName': 'TEXCOORD',\
        'SemanticIndex': '1', 'Format': 'R32G32B32A32_FLOAT', 'InputSlot': '0',\
        'AlignedByteOffset': '64', 'InputSlotClass': 'per-vertex',\
        'InstanceDataStepRate': '0'}, {'id': '8', 'SemanticName': 'BLENDWEIGHT',\
        'SemanticIndex': '0', 'Format': 'R8G8B8A8_UNORM', 'InputSlot': '0',\
        'AlignedByteOffset': '80', 'InputSlotClass': 'per-vertex',\
        'InstanceDataStepRate': '0'}, {'id': '9', 'SemanticName': 'BLENDINDICES',\
        'SemanticIndex': '0', 'Format': 'R8G8B8A8_UINT', 'InputSlot': '0',\
        'AlignedByteOffset': '84', 'InputSlotClass': 'per-vertex', 'InstanceDataStepRate': '0'}]})

def make_vpa8_fmt():
    return({'stride': '40', 'topology': 'trianglelist', 'format': 'DXGI_FORMAT_R16_UINT',\
    'elements': [{'id': '0', 'SemanticName': 'POSITION', 'SemanticIndex': '0',\
    'Format': 'R32G32B32_FLOAT', 'InputSlot': '0', 'AlignedByteOffset': '0',\
    'InputSlotClass': 'per-vertex', 'InstanceDataStepRate': '0'}, {'id': '1',\
    'SemanticName': 'TEXCOORD', 'SemanticIndex': '0', 'Format': 'R32G32_FLOAT',\
    'InputSlot': '0', 'AlignedByteOffset': '12', 'InputSlotClass': 'per-vertex',\
    'InstanceDataStepRate': '0'}, {'id': '2', 'SemanticName': 'COLOR',\
    'SemanticIndex': '0', 'Format': 'R8G8B8A8_UNORM', 'InputSlot': '0',\
    'AlignedByteOffset': '20', 'InputSlotClass': 'per-vertex', 'InstanceDataStepRate': '0'},\
    {'id': '3', 'SemanticName': 'COLOR', 'SemanticIndex': '1', 'Format': 'R8G8B8A8_UNORM',\
    'InputSlot': '0', 'AlignedByteOffset': '24', 'InputSlotClass': 'per-vertex',\
    'InstanceDataStepRate': '0'}, {'id': '4', 'SemanticName': 'BLENDINDICES',\
    'SemanticIndex': '0', 'Format': 'R8G8B8A8_UINT', 'InputSlot': '0',\
    'AlignedByteOffset': '28', 'InputSlotClass': 'per-vertex', 'InstanceDataStepRate': '0'},\
    {'id': '5', 'SemanticName': 'BLENDWEIGHT', 'SemanticIndex': '0',\
    'Format': 'R8G8B8A8_SNORM', 'InputSlot': '0', 'AlignedByteOffset': '32',\
    'InputSlotClass': 'per-vertex', 'InstanceDataStepRate': '0'}, {'id': '6',\
    'SemanticName': 'NORMAL', 'SemanticIndex': '0', 'Format': 'R8G8B8A8_SNORM',\
    'InputSlot': '0', 'AlignedByteOffset': '36', 'InputSlotClass': 'per-vertex',\
    'InstanceDataStepRate': '0'}]})

def parse_info_block (f):
    return {'name': f.read(64).split(b'\x00')[0].decode('ASCII'),\
        'matrix': [list(struct.unpack("<4f", f.read(16))) for x in range(4)],\
        'v0': list(struct.unpack("<3f", f.read(12)))}

def parse_rty2_block (f):
    return {'material_variant': struct.unpack("<I", f.read(4))[0],\
        'unknown': struct.unpack("<B", f.read(1))[0],\
        'v0': list(struct.unpack("<3f", f.read(12)))}

def parse_rty3_block (f):
    return {'material_variant': struct.unpack("<B", f.read(1))[0],\
        'unknown': struct.unpack("<B", f.read(1))[0]}

def parse_lig3_block (f): #lighting, thank you @lm
    return {'color': list(struct.unpack("<4f", f.read(16))),\
        'light_flags': struct.unpack("<B", f.read(1))[0],\
        'light_intensity': struct.unpack("<f", f.read(4))[0],\
        'light_angles': list(struct.unpack("<2f", f.read(8))),\
        'light_ranges': list(struct.unpack("<2f", f.read(8)))}

def parse_infy_block (f):
    return {'v0': list(struct.unpack("<I", f.read(4)))}

def parse_infz_block (f):
    return {'v0': list(struct.unpack("<4I", f.read(16)))}

def parse_bbox_block (f):
    return {'bbox_min': list(struct.unpack("<4f", f.read(16))),\
        'bbox_max': list(struct.unpack("<4f", f.read(16))),\
        'bbox_mid': list(struct.unpack("<4f", f.read(16)))}

def parse_chid_block (f):
    block = {}
    block['parent'] = f.read(64).split(b'\x00')[0].decode('ASCII')
    num_children, = struct.unpack("<I", f.read(4))
    block['children'] = [f.read(64).split(b'\x00')[0].decode('ASCII') for x in range(num_children)]
    return(block)

def parse_jntv_block (f):
    # per @lm: rotation_mode values 1-6 are xyz,xzy,yxz,yzx,zxy,zyx
    rot_values = ['', 'xyz', 'xzy' , 'yxz', 'yzx', 'zxy', 'zyx']
    jntv_block = {'rotation_values': list(struct.unpack("<4f", f.read(16))),\
        'rotation_mode': struct.unpack("<I", f.read(4))[0]}
    if jntv_block['rotation_mode'] in range(1,7):
        axis_qs = {}
        axis_qs['x'] = Quaternion(axis=(1.0, 0.0, 0.0), radians=jntv_block['rotation_values'][0])
        axis_qs['y'] = Quaternion(axis=(0.0, 1.0, 0.0), radians=jntv_block['rotation_values'][1])
        axis_qs['z'] = Quaternion(axis=(0.0, 0.0, 1.0), radians=jntv_block['rotation_values'][2])
        q = (axis_qs[rot_values[jntv_block['rotation_mode']][0]]
            * axis_qs[rot_values[jntv_block['rotation_mode']][1]]
            * axis_qs[rot_values[jntv_block['rotation_mode']][2]])
        jntv_block['rotation_q'] = q.elements.tolist()
    return(jntv_block)

def parse_mat4_block (f):
    def read_mat4_string(f):
        return(f.read(0x40).rstrip(b'\x00').decode('ASCII'))
    count, = struct.unpack("<I", f.read(4))
    mat_data = parse_data_blocks(f)
    mat_blocks = []
    for i in range(count):
        data_block = io.BytesIO(mat_data[i*0x180:(i+1)*0x180])
        mat_block = {'material_name': read_mat4_string(data_block), 'textures': []}
        for _ in range(4): # There appear to be 4 texture slots, many are left blank though.
            name = read_mat4_string(data_block)
            mat_block['textures'].append({'name': name})
        mat_block['float_list'] = list(struct.unpack("<12f", data_block.read(48)))
        mat_block['unk_values'] = list(struct.unpack("<fifi", data_block.read(16)))
        mat_blocks.append(mat_block)
    return(mat_blocks)

def parse_mat6_block (f):
    count, = struct.unpack("<I", f.read(4))
    mat_blocks = []
    for i in range(count):
        segment_length, = struct.unpack("<I", f.read(4))
        data = parse_data_blocks(f)
        with io.BytesIO(data) as block:
            magic = block.read(4).decode('ASCII')
            flags, part_size = struct.unpack("<2I", block.read(8))
            unk0 = struct.unpack("<7I", block.read(28))
            count_parameters, unk1, count_textures, = struct.unpack("<3I", block.read(12))
            parameters = []
            for j in range(count_parameters):
                parameters.append(list(struct.unpack("<4f", block.read(16))))
            textures_flags = []
            for j in range(count_textures):
                textures_flags.append(list(struct.unpack("<4I", block.read(16))))
            unk2 = []
            remaining_distance = part_size - block.tell()
            if remaining_distance > 0:
                unk2 = list(struct.unpack("<{}H".format(remaining_distance//2), block.read(remaining_distance)))
            mate_magic = block.read(4).decode('ASCII')
            mate_flags, mate_part_size, name_len1 = struct.unpack("<3I", block.read(12))
            current_mat_name = block.read(name_len1).split(b'\x00')[0].decode('ASCII')
            name_len2, = struct.unpack("<I", block.read(4))
            textures = []
            for j in range(count_textures):
                textures.append({'name': block.read(name_len2).split(b'\x00')[0].decode('ASCII'),\
                    'flags': textures_flags[j]})
        mat_blocks.append({'material_name': current_mat_name, 'MATM_flags': flags, 'MATE_flags': mate_flags, \
            'unk0': unk0, 'parameters': parameters, 'textures': textures})
    return(mat_blocks)

def parse_matu_block (f):
    count, size = struct.unpack("<2I", f.read(8))
    mat_blocks = []
    for i in range(count):
        matm_block_start = f.tell()
        magic = f.read(4).decode('ASCII')
        flags, part_size = struct.unpack("<2I", f.read(8))
        unk0 = struct.unpack("<7I", f.read(28))
        count_parameters, unk1, count_textures, = struct.unpack("<3I", f.read(12))
        parameters = []
        for j in range(count_parameters):
            parameters.append(list(struct.unpack("<4f", f.read(16))))
        textures_flags = []
        for j in range(count_textures):
            textures_flags.append(list(struct.unpack("<4I", f.read(16))))
        unk2 = []
        remaining_distance = matm_block_start + part_size - f.tell()
        if remaining_distance > 0:
            unk2 = list(struct.unpack("<{}H".format(remaining_distance//2), f.read(remaining_distance)))
        mate_magic = f.read(4).decode('ASCII')
        mate_block_start = f.tell()
        mate_flags, mate_part_size, name_len1 = struct.unpack("<3I", f.read(12))
        current_mat_name = f.read(name_len1).split(b'\x00')[0].decode('ASCII')
        name_len2, = struct.unpack("<I", f.read(4))
        textures = []
        for j in range(count_textures):
            textures.append({'name': f.read(name_len2).split(b'\x00')[0].decode('ASCII'),\
                'flags': textures_flags[j]})
        remaining_distance = mate_block_start + mate_part_size - f.tell()
        if remaining_distance > 0:
            mate_unk = list(struct.unpack("<{}H".format(remaining_distance//2), f.read(remaining_distance)))
        mat_blocks.append({'material_name': current_mat_name, 'MATM_flags': flags, 'MATE_flags': mate_flags, \
            'unk0': unk0, 'parameters': parameters, 'textures': textures})
    return(mat_blocks)

def parse_bon3_block (f):
    int0, = struct.unpack("<I", f.read(4))
    mesh_name = f.read(64).split(b'\x00')[0].decode('ASCII')
    int1, = struct.unpack("<I", f.read(4))
    matm = []
    for i in range(3):
        matm.append(parse_data_blocks(f))
    addr_bone = 0
    joints = []
    while (addr_bone < len(matm[0])):
        name = matm[0][addr_bone:addr_bone+64].split(b'\x00')[0].decode('ASCII')
        if not name == '':
            joints.append(name)
        addr_bone += 64
    addr_bone = 0
    bones = []
    while (addr_bone < len(matm[1])):
        name = matm[1][addr_bone:addr_bone+64].split(b'\x00')[0].decode('ASCII')
        if not name == '':
            offset_mat = [list(struct.unpack("<4f", matm[2][addr_bone:addr_bone+16])),\
                list(struct.unpack("<4f", matm[2][addr_bone+16:addr_bone+32])),\
                list(struct.unpack("<4f", matm[2][addr_bone+32:addr_bone+48])),\
                list(struct.unpack("<4f", matm[2][addr_bone+48:addr_bone+64]))]
            bones.append({'name': name, 'offset_mat': offset_mat})
        addr_bone += 64
    return({'mesh_name': mesh_name, 'joints': joints, 'bones': bones})

KF_DTYPE = numpy.dtype([('data','<f4',(4,)), ('pad','V48'), ('tick','<u4'), ('flag','<u4')])

def parse_kan7_block (f):
    header = struct.unpack("<10I", f.read(40))
    raw_blocks = {}
    for i in range(5):
        if header[i] > 0:
            _ = f.seek(4,1) #Block size
            raw_blocks[i] = parse_data_blocks(f)
    blocks = {}
    for i, raw_bytes in raw_blocks.items():
        magic = raw_bytes[:4].decode('utf-8')
        version, _, num_kf, flags, mode = struct.unpack_from("<5I", raw_bytes, 4)
        # Keyframes start after 4 (magic) + 20 (header) + 40 (seek) = 64 bytes
        kf_array = numpy.frombuffer(raw_bytes, dtype=KF_DTYPE, count=num_kf, offset=64)
        blocks[i] = {'flags': flags, 'mode': mode, 'data': kf_array['data'],
            'ticks': kf_array['tick'], 'flags_kf': kf_array['flag']}
    return(blocks)

# Thank you to Kyuuhachi for partially reversing VPA7/VPA8 and sharing his findings with me!
def parse_vpa78_block (f, block_type):
    count, size1 = struct.unpack("<2I", f.read(8))
    if block_type == 'VPA7':
        p_arr_v = [struct.unpack("<I4f4I8f12I", f.read(116)) for i in range(count)]
        buffer_v = parse_data_blocks(f)
        size2, = struct.unpack("<I", f.read(4))
        p_arr_i = [struct.unpack("<I", f.read(4)) for i in range(count)]
        buffer_i = parse_data_blocks(f)
    else: #VPA8
        size2, = struct.unpack("<I", f.read(4))
        with io.BytesIO(parse_data_blocks(f)) as ff:
            p_arr_v = [struct.unpack("<4f4I8f13I", ff.read(116)) for i in range(count)]
        buffer_v = b''.join([parse_data_blocks(f) for i in range(math.ceil(size1 / 0x40000))]) # len(data1) == size1
        with io.BytesIO(parse_data_blocks(f)) as ff:
            p_arr_i = [struct.unpack("<3I", ff.read(12)) for i in range(count)]
        buffer_i = b''.join([parse_data_blocks(f) for i in range(math.ceil((size2 / 2) / 0x40000))]) # len(data2) * 2 == size2
    fmt_struct = make_vpa8_fmt()
    section_info = []
    mesh_buffers = []
    pointer_v = 0
    pointer_i = 0
    for i in range(count):
        mesh = {}
        if block_type == 'VPA7':
            mesh["header"] = { 'nVerts': p_arr_v[i][0], 'center': p_arr_v[i][1:5], 'v_unk0': p_arr_v[i][5], 'material_id': p_arr_v[i][6],\
                'v_unk1': p_arr_v[i][7], 'num_vertices': p_arr_v[i][8], 'min': p_arr_v[i][9:13],\
                'max': p_arr_v[i][13:17], 'v_unk3': p_arr_v[i][17:21], 'bone_palette': p_arr_v[i][21:29],\
                'num_indices': p_arr_i[i][0] }
        else: #VPA8
            mesh["header"] = { 'center': p_arr_v[i][0:4], 'v_unk0': p_arr_v[i][4], 'material_id': p_arr_v[i][5],\
                'v_unk1': p_arr_v[i][6], 'num_vertices': p_arr_v[i][7], 'min': p_arr_v[i][8:12],\
                'max': p_arr_v[i][12:16], 'v_unk3': p_arr_v[i][16:20], 'bone_palette': p_arr_v[i][20:29],\
                'i_unk0': p_arr_i[i][0], 'num_indices': p_arr_i[i][1], 'i_unk1': p_arr_i[i][2] }
        mesh["block_size"] = fmt_struct['stride']
        mesh["vertex_count"] = mesh["header"]["num_vertices"]
        ib = read_ib_stream(buffer_i[pointer_i:pointer_i+mesh["header"]["num_indices"]*2], fmt_struct)
        vb = read_vb_stream(buffer_v[pointer_v:pointer_v+mesh["header"]["num_vertices"]*40], fmt_struct)
        # Weights are read as *signed* normalized floats, and -1.0 is full weight, so any -1.0 must become 1.0
        for j in range(len(vb[5]['Buffer'])):
            vb[5]['Buffer'][j] = [abs(x) for x in vb[5]['Buffer'][j]]
        # Map bone palette to mesh global indices
        to_global = [0] + list(mesh["header"]['bone_palette'])
        try:
            for j in range(len(vb[4]['Buffer'])):
                vb[4]['Buffer'][j] = [to_global[x]//3 for x in vb[4]['Buffer'][j]]
        except IndexError:
            print("Unable to convert local bone indices to mesh global, skipping...")
        section_info.append(mesh)
        mesh_buffers.append({'fmt': fmt_struct, 'ib': ib, 'vb': vb, 'material': mesh["header"]["material_id"]})
        pointer_i += mesh["header"]["num_indices"]*2
        pointer_v += mesh["header"]["num_vertices"]*40
    return(section_info, mesh_buffers)

def parse_vpax_block (f, block_type, trim_for_gpu = False):
    count, = struct.unpack("<I", f.read(4))
    indices = []
    vertices = []
    mesh_buffers = []
    for i in range(count):
        print("Decompressing vertex buffer {0}".format(i))
        size, = struct.unpack("<I", f.read(4))
        blocks = 1
        if block_type == 'VPA9':
            blocks = math.ceil(size / 0x40000)
        if block_type == 'VPAU':
            data = f.read(size)
        else:
            data = b''.join([parse_data_blocks(f) for i in range(blocks)])
        vertices.append(data)
    for i in range(count):
        print("Decompressing index buffer {0}".format(i))
        size, = struct.unpack("<I", f.read(4))
        blocks = 1
        if block_type == 'VPA9':
            blocks = math.ceil(size / 0x40000)
        if block_type == 'VPAU':
            data = f.read(size * 2)
        else:
            data = b''.join([parse_data_blocks(f) for i in range(blocks)])
        indices.append(data)
    section_info = []
    for i in range(count):
        with io.BytesIO(vertices[i]) as vb_stream:
            mesh = {}
            mesh["header"] = {'name': vb_stream.read(4).decode('ASCII'), 'version': struct.unpack("<I", vb_stream.read(4))[0],\
                'bbox_mid': struct.unpack("<4f", vb_stream.read(16)), 'bbox_min': struct.unpack("<4f", vb_stream.read(16)),\
                'bbox_max': struct.unpack("<4f", vb_stream.read(16))}
            mesh["header"]["vertex_count"], mesh["header"]["data_size"], mesh["header"]["fmt_bitmask"],\
                mesh["header"]["total_attr"] = struct.unpack("<4I", vb_stream.read(16))
            n_attr = mesh["header"]["total_attr"]
            mesh["header"]["attr_format"] = list(struct.unpack("<{}I".format(n_attr), vb_stream.read(n_attr * 4)))
            mesh["header"]["attr_offset"] = list(struct.unpack("<{}I".format(n_attr), vb_stream.read(n_attr * 4)))
            mesh["header"]["attr_stride"] = list(struct.unpack("<{}I".format(n_attr), vb_stream.read(n_attr * 4)))
            mesh["header"]["attr_bitmask"] = list(struct.unpack("<{}I".format(n_attr), vb_stream.read(n_attr * 4)))
            mesh["header"]["material_id"], = struct.unpack("<I", vb_stream.read(4))
            mesh["header"]["unk"] = list(struct.unpack("<8I", vb_stream.read(32)))
            if mesh["header"]["name"] == 'VPAC':
                fmt_struct = make_fmt(mesh["header"]["fmt_bitmask"], game_version = {'VPA9':1, 'VPAX':1, 'VP11':2, 'VPAU':1}[block_type])
                mesh["block_size"] = int(fmt_struct['stride'])
                #vb = vb_stream.read(mesh["block_size"] * mesh["header"]["vertex_count"])
                vb = read_vb_stream(vb_stream.read(mesh["block_size"] * mesh["header"]["vertex_count"]), fmt_struct, e = '<')
                ib = read_ib_stream(indices[i], fmt_struct, e = '<')
                if trim_for_gpu == True and fmt_struct['stride'] == '160':
                    mesh_buffers.append({'fmt': make_88_fmt(), 'ib': ib,\
                        'vb': [vb[i] for i in [0,1,4,5,6,7,8,9,12,14]],\
                        'material': mesh["header"]["material_id"]})
                else:
                    mesh_buffers.append({'fmt': fmt_struct, 'ib': ib, 'vb': vb, 'material': mesh["header"]["material_id"],
                        'fmt_bitmask': mesh["header"]["fmt_bitmask"]})
            section_info.append(mesh)
    return(section_info, mesh_buffers)

# Vectorised Hamilton product for (N, 4) arrays in [w, x, y, z] format
def multiply_quats_w_numpy (q1, q2):
    w1, x1, y1, z1 = q1[..., 0], q1[..., 1], q1[..., 2], q1[..., 3]
    w2, x2, y2, z2 = q2[..., 0], q2[..., 1], q2[..., 2], q2[..., 3]
    return numpy.stack([
        w1*w2 - x1*x2 - y1*y2 - z1*z2,
        w1*x2 + x1*w2 + y1*z2 - z1*y2,
        w1*y2 - x1*z2 + y1*w2 + z1*x2,
        w1*z2 + x1*y2 - y1*x2 + z1*w2
    ], axis=-1)

def transform_rotations_with_jntv (xyz, base_q_wxyz, rotation_mode):
    rot_values = ['', 'xyz', 'xzy', 'yxz', 'yzx', 'zxy', 'zyx']
    order = rot_values[rotation_mode]
    # Convert xyz from Euler angles (in degrees) to a quaternion (wxyz)
    half_rad = numpy.radians(xyz) * 0.5
    c, s = numpy.cos(half_rad), numpy.sin(half_rad)
    zeros = numpy.zeros_like(c[:, 0])
    axis_qs = {'x': numpy.stack([c[:, 0], s[:, 0], zeros, zeros], axis=-1),
        'y': numpy.stack([c[:, 1], zeros, s[:, 1], zeros], axis=-1),
        'z': numpy.stack([c[:, 2], zeros, zeros, s[:, 2]], axis=-1)}
    # Multiply axes in rotation_mode order, multiply by base_q (the JNTV quaternion), and conjugate the result
    raw_q = multiply_quats_w_numpy(multiply_quats_w_numpy(axis_qs[order[0]], axis_qs[order[1]]), axis_qs[order[2]])
    final_q = multiply_quats_w_numpy(raw_q, numpy.asarray(base_q_wxyz, dtype=numpy.float64))
    final_q[:, 1:] *= -1.0 # Conjugate (negate x, y, z)
    return final_q[:, [1, 2, 3, 0]].tolist() # wxyz -> xyzw

def obtain_animation_data (f, it3_contents):
    kan_blocks = [i for i in range(len(it3_contents)) if it3_contents[i]['type'] in ['KAN7']]
    jntv_rotation = {it3_contents[i]['info_name']: it3_contents[i]['data']['rotation_q']
        for i in range(len(it3_contents))
        if it3_contents[i]['type'] in ['JNTV'] and 'rotation_q' in it3_contents[i]['data']}
    full_ani_struct = []
    import time
    for i in range(len(kan_blocks)):
        print("Processing animation section {0}".format(it3_contents[kan_blocks[i]]['info_name']))
        f.seek(it3_contents[kan_blocks[i]]['section_start_offset'],0)
        ani_data = parse_kan7_block(f)
        for ani_channel, ch_data in ani_data.items():
            if ani_channel in [0,1,2]:
                if ani_channel == 1:
                    if ch_data['mode'] in range(1, 7):
                        # Rotations is in Euler angles, modified by JNTV (base_q)
                        base_q = jntv_rotation.get(it3_contents[kan_blocks[i]]['info_name'], numpy.array([1.0, 0.0, 0.0, 0.0]))
                        rotations = transform_rotations_with_jntv(ch_data['data'][:, :3], base_q, ch_data['mode'])
                    elif ch_data['mode'] == 7:
                        # Data is in quaternions, only conjugation is needed
                        rotations = ch_data['data'].copy()
                        rotations[:, :3] *= -1.0
                    else: # There is a mode 8, which I haven't come across.  Mode 0 is for transform / scale.
                        print("Warning! Unhandled rotation mode: {}.  Please report.".format(ch_data['mode'] == 7))
                    full_ani_struct.append({'bone': it3_contents[kan_blocks[i]]['info_name'],
                        'type': ani_channel, 'inputs': ch_data['ticks'], 'outputs': rotations})
                else:
                    full_ani_struct.append({'bone': it3_contents[kan_blocks[i]]['info_name'],
                        'type': ani_channel, 'inputs': ch_data['ticks'], 'outputs': ch_data['data'][:, :3].copy()})
    return(full_ani_struct)

def obtain_mesh_data (f, it3_contents, it3_filename, preserve_gl_order = False, trim_for_gpu = False):
    vpax_blocks = [i for i in range(len(it3_contents)) if it3_contents[i]['type']
        in ['VPA7', 'VPA8', 'VPA9', 'VPAX', 'VP11', 'VPAU']]
    mat_blocks = {it3_contents[i]['info_name']:it3_contents[i]['data'] for i in range(len(it3_contents))
        if it3_contents[i]['type'] in ['MAT4', 'MAT6', 'MATU']}
    meshes = []
    for i in range(len(vpax_blocks)):
        print("Processing mesh section {0}".format(it3_contents[vpax_blocks[i]]['info_name']))
        f.seek(it3_contents[vpax_blocks[i]]['section_start_offset'])
        if it3_contents[vpax_blocks[i]]['type'] in ['VPA7', 'VPA8']:
            it3_contents[vpax_blocks[i]]["data"], mesh_data = parse_vpa78_block(f, it3_contents[vpax_blocks[i]]['type'])
            node_list = [it3_contents[vpax_blocks[i]]['info_name']]
        else:
            it3_contents[vpax_blocks[i]]["data"], mesh_data = parse_vpax_block(f, it3_contents[vpax_blocks[i]]['type'], trim_for_gpu)
            # For some reason Ys VIII starts numbering at 1 (root is node 1, not node 0)
            node_list = [it3_filename[:-4]]
        if it3_contents[vpax_blocks[i]]['info_name'] in mat_blocks:
            for j in range(len(mesh_data)):
                if mesh_data[j]['material'] < len(mat_blocks[it3_contents[vpax_blocks[i]]['info_name']]):
                    mesh_data[j]['material'] = mat_blocks[it3_contents[vpax_blocks[i]]['info_name']][mesh_data[j]['material']]
        if preserve_gl_order == False: # Swap triangles from OpenGL to D3D order
            for j in range(len(mesh_data)):
                mesh_data[j]['ib'] = [[x[0],x[2],x[1]] for x in mesh_data[j]['ib']]
        bone_section = [x for x in it3_contents if x['type'] == 'BON3'\
            and x['info_name'] == it3_contents[vpax_blocks[i]]['info_name']]
        if len(bone_section) > 0:
            node_list.extend(bone_section[0]['data']['joints'])
        meshes.append({'name': it3_contents[vpax_blocks[i]]['info_name'], 'meshes': mesh_data,\
            'node_list': node_list})
    return(it3_contents, meshes)

def write_fmt_ib_vb (mesh_buffer, filename, node_list = [], complete_maps = False):
    print("Writing submesh {0}".format(filename))
    write_fmt(mesh_buffer['fmt'], filename + '.fmt')
    write_ib(mesh_buffer['ib'], filename +  '.ib', mesh_buffer['fmt'])
    write_vb(mesh_buffer['vb'], filename +  '.vb', mesh_buffer['fmt'])
    if len(node_list) > 0:
        # Find vertex groups referenced by vertices so that we can cull the empty ones
        active_nodes = list(set(list(chain.from_iterable([x["Buffer"] for x in mesh_buffer["vb"] \
            if x["SemanticName"] == 'BLENDINDICES'][0]))))
        vgmap_json = {}
        for i in range(len(node_list)):
            if (i in active_nodes) or (complete_maps == True):
                vgmap_json[node_list[i]] = i
        with open(filename + '.vgmap', 'wb') as f:
            f.write(json.dumps(vgmap_json, indent=4).encode("utf-8"))
    if 'material' in mesh_buffer and type(mesh_buffer['material']) == dict:
        with open(filename + '.material', 'wb') as f:
            f.write(json.dumps({'material_name': mesh_buffer['material']['material_name']}, indent=4).encode("utf-8"))
    return

# Accepts base_format of 4-8 and 10, older formats are already exported as .itp.  Depth textures not supported.
def dds_header (base_format, sub_format, dwHeight, dwWidth, dwMipMapCount):
    dwFlags, dwCaps = 0x1007, 0x1000
    dwDepth = 1
    if dwMipMapCount > 1:
        dwFlags += 0x20000
        dwCaps += 0x400008
    if base_format in [4,5]:
        block_comp = False
        dwFlags += 0x8
        dwFourCC = b'\x00\x00\x00\x00'
        if base_format == 4:
            dwPitchOrLinearSize = (dwWidth * 16 + 7) // 8
            if sub_format == 1: # B4G4R4A4_UNORM
                dwRGBBitCount, dwRGBABitMask, pixelflags = 16, [0x0F00, 0x00F0, 0x000F, 0xF000], 0x41
            elif sub_format == 2: # B5G5R5A1_UNORM
                dwRGBBitCount, dwRGBABitMask, pixelflags = 16, [0x7C00, 0x03E0, 0x001F, 0x8000], 0x41
            elif sub_format == 3: # B5G6R5_UNORM
                dwRGBBitCount, dwRGBABitMask, pixelflags = 16, [0xF800, 0x07E0, 0x001F, 0], 0x40
        else: # B8G8R8A8_UNORM
            dwPitchOrLinearSize = (dwWidth * 32 + 7) // 8
            dwRGBBitCount, dwRGBABitMask, pixelflags = 32, [0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000], 0x41
    elif base_format in [6, 7, 8, 10]:
        block_comp = True
        dwFlags += 0x80000
        dwFourCC = {6:b'DXT1', 7:b'DXT3', 8:b'DXT5', 10:b'DX10'}[base_format]
        dwPitchOrLinearSize = max(1,(dwWidth+3)//4) * max(1,(dwHeight+3)//4) * {6:8, 7:16, 8:16, 10:16}[base_format]
        dwRGBBitCount, dwRGBABitMask, pixelflags = 0, [0,0,0,0], 0x4
    header_info = {'dwSize': 124, 'dwFlags': dwFlags, 'dwHeight': dwHeight,\
        'dwWidth': dwWidth, 'dwPitchOrLinearSize': dwPitchOrLinearSize,\
        'dwDepth': dwDepth, 'dwMipMapCount': dwMipMapCount, 'pixel_format': {'dwSize': 32,\
        'dwFlags': pixelflags, 'dwFourCC': dwFourCC, 'dwRGBBitCount': dwRGBBitCount, 'dwRBitMask': dwRGBABitMask[0],\
        'dwGBitMask':  dwRGBABitMask[1], 'dwBBitMask':  dwRGBABitMask[2], 'dwABitMask':  dwRGBABitMask[3]},
        'dwCaps': dwCaps, 'dwCaps2': 0, 'dwCaps3': 0, 'dwCaps4': 0}
    header = b'DDS ' + struct.pack("<18I", *([header_info['dwSize'], header_info['dwFlags'],\
        header_info['dwHeight'], header_info['dwWidth'], header_info['dwPitchOrLinearSize'],\
        header_info['dwDepth'], header_info['dwMipMapCount']] + [0 for x in range(11)]))
    header += struct.pack("<2I", header_info["pixel_format"]['dwSize'], header_info["pixel_format"]['dwFlags'])
    header += dwFourCC
    header += struct.pack("<5I", header_info["pixel_format"]['dwRGBBitCount'], header_info["pixel_format"]['dwRBitMask'],\
        header_info["pixel_format"]['dwGBitMask'], header_info["pixel_format"]['dwBBitMask'],\
        header_info["pixel_format"]['dwABitMask'])
    header += struct.pack("<5I", header_info['dwCaps'], header_info['dwCaps2'], header_info['dwCaps3'],\
        header_info['dwCaps4'], 0)
    if dwFourCC == b'DX10':
        bc7_dxt10_header = {'dxgiFormat': 98, 'resourceDimension': 3, 'miscFlag': 0, 'arraySize': 1, 'miscFlags2': 0}
        header += struct.pack("<5I", bc7_dxt10_header['dxgiFormat'], bc7_dxt10_header['resourceDimension'],\
            bc7_dxt10_header['miscFlag'], bc7_dxt10_header['arraySize'],\
            bc7_dxt10_header['miscFlags2'])
    return(header)

# Like everything else in this script, adapted from TwnKey's work.  TwnKey credits GFD studio.
def morton (t, sx, sy):
    num = [1,1,t,sx,sy,0,0]
    while num[3] > 1 or num[4] > 1:
        if num[3] > 1:
            num[5] += num[1] * (num[2] & 1)
            num[2] >>= 1
            num[1] *= 2
            num[3] >>= 1
        if num[4] > 1:
            num[6] += num[0] * (num[2] & 1)
            num[2] >>= 1
            num[0] *= 2
            num[4] >>= 1
    return(num[6] * sx + num[5])

def unswizzle (texture_data, dwHeight, dwWidth, block_size):
    if block_size in [8,16]: # Block compression
        gridWidth, gridHeight = math.ceil(dwWidth/4), math.ceil(dwHeight/4)
    else: # Uncompressed ARGB
        gridWidth, gridHeight = dwWidth, dwHeight
    morton_seq = [morton(x,8,8) for x in range(64)]
    output = bytearray(gridWidth * gridHeight * block_size)
    data_index = 0
    for y in range((gridHeight + 7) // 8):
        for x in range((gridWidth + 7) // 8):
            for t in range(64):
                y_offset = (y * 8) + (morton_seq[t] // 8)
                x_offset = (x * 8) + (morton_seq[t] % 8)
                if (x_offset < gridWidth) and (y_offset < gridHeight):
                    dest_index = block_size * (y_offset * gridWidth + x_offset)
                    output[dest_index:dest_index+block_size] = texture_data[data_index:data_index+block_size]
                    data_index += block_size
    return(output)

def unswizzle_no_tiles (texture_data, dwHeight, dwWidth, block_size):
    if block_size in [8,16]: # Block compression
        gridWidth, gridHeight = math.ceil(dwWidth/4), math.ceil(dwHeight/4)
    else: # Uncompressed ARGB
        gridWidth, gridHeight = dwWidth, dwHeight
    morton_seq = [morton(x, gridHeight, gridWidth) for x in range(gridWidth * gridHeight)]
    output = bytearray(gridWidth * gridHeight * block_size)
    data_index = 0
    for t in range(gridWidth * gridHeight):
        y_offset = morton_seq[t] % gridHeight
        x_offset = morton_seq[t] // gridHeight
        dest_index = block_size * (y_offset * gridWidth + x_offset)
        output[dest_index:dest_index+block_size] = texture_data[data_index:data_index+block_size]
        data_index += block_size
    return(output)

# ITP information from github.com/Aureole-Suite/Cradle, HUGE thank you to Kyuuhachi
def parse_texi_block (f):
    section_info = []
    valid_bpps = [0,1,2,4,5,6,7,8,10]
    bpp_multipliers = {0:8,1:8,2:8,4:0x10,5:0x20,6:4,7:8,8:8,10:8}
    texture_data = bytes()
    num_mipmaps = 0 #DDS convention, count includes the primary texture image
    if f.read(4) == b'ITP\xff':
        while True:
            section = {"type": f.read(4).decode('ASCII')}
            size, = struct.unpack("<I", f.read(4))
            if section["type"] == 'IHDR':
                section["data"] = {}
                section["data"]["section_size"], section["data"]["dwWidth"], section["data"]["dwHeight"],\
                    section["data"]["compressed_size"], section["data"]["itp_revision"], section["data"]["base_format"],\
                    section["data"]["pixel_tile_format"], section["data"]["pixel_bit_format"], section["data"]["compression_type"],\
                    section["data"]["multi_plane"], section["data"]["unk1"] = struct.unpack("<4I6HI", f.read(32))
            elif section["type"] == 'IALP':
                section["data"] = {}
                section["data"]["section_size"], section["data"]["use_alpha"], section["data"]["unk0"] = struct.unpack("<I2H", f.read(8))
            elif section["type"] == 'IMIP':
                section["data"] = {}
                section["data"]["section_size"], section["data"]["mipmap_type"], section["data"]["num_mipmaps"],\
                    section["data"]["unk0"] = struct.unpack("<I2HI", f.read(12))
            elif section["type"] == 'IHAS':
                section["data"] = list(struct.unpack("<2I2f", f.read(16)))
            elif section["type"] == 'IDAT':
                section["data"] = {}
                section["data"]["section_size"], section["data"]["unk0"], section["data"]["mipmap_num"] = struct.unpack("<I2H", f.read(8))
                ihdr = [x for x in section_info if x['type'] == 'IHDR']
                if len(ihdr) > 0:
                    mipmap_num = section["data"]["mipmap_num"]
                    #16-bit ARGB, 32-bit ARGB, BC1, BC2, BC3, BC7
                    block_size = {4:2, 5:4, 6:8, 7:16, 8:16, 10:16}[ihdr[0]['data']['base_format']]
                    if (ihdr[0]['data']['compression_type'] & 0xFFFFFF00):
                        section["data"]["bug_report"] = 'Not expected in TwnKey\'s code'
                        section["data"]["unk1"], section["data"]["unk2"] = struct.unpack("<2I", f.read(8))
                        texture_data += parse_data_blocks(f)
                    else:
                        mipWidth = max(1, ihdr[0]['data']['dwWidth'] >> mipmap_num)
                        mipHeight = max(1, ihdr[0]['data']['dwHeight'] >> mipmap_num)
                        expected_size = (bpp_multipliers[ihdr[0]['data']['base_format']] * mipWidth * mipHeight // 8)
                        rawtexdata = bytearray()
                        if ihdr[0]['data']['compression_type'] in [1,3]:
                            rawtexdata.extend(parse_data_blocks(f))
                        elif ihdr[0]['data']['compression_type'] == 2:
                            while len(rawtexdata) < expected_size:
                                rawtexdata.extend(parse_data_blocks(f))
                        elif ihdr[0]['data']['base_format'] in valid_bpps:
                            rawtexdata.extend(f.read(expected_size))
                        else:
                            f.seek(size-8,1)
                        if len(rawtexdata) > 0:
                            # 0: None, 3: Swizzle, 4: PS4 Tiled Swizzle.
                            # From cradle: 1 & 2 are older swizzle formats not in ITP v3
                            if ihdr[0]['data']['pixel_tile_format'] == 3:
                                rawtexdata = unswizzle_no_tiles(rawtexdata, mipHeight, mipWidth, block_size)
                            elif ihdr[0]['data']['pixel_tile_format'] == 4:
                                rawtexdata = unswizzle(rawtexdata, mipHeight, mipWidth, block_size)
                            texture_data += rawtexdata
                            num_mipmaps += 1
                else:
                    f.seek(size-8,1)
            elif section["type"] == 'IEND':
                break
            else:
                f.seek(size,1)
            if section["type"] == 'IDAT':
                if not 'IDAT' in [x['type'] for x in section_info]:
                    section_info.append({'type': 'IDAT', 'data': []})
                section_info[[x['type'] for x in section_info].index('IDAT')]['data'].append(section['data'])
            else:
                section_info.append(section)
        if len(texture_data) > 0:
            texture = dds_header(ihdr[0]['data']['base_format'], ihdr[0]['data']["pixel_bit_format"],
                ihdr[0]['data']['dwHeight'], ihdr[0]['data']['dwWidth'], num_mipmaps) + texture_data
        else:
            texture = b''
    else:
        texture = b''
    return(section_info, texture)

def obtain_textures (f, it3_contents):
    texi_blocks = [i for i in range(len(it3_contents)) if it3_contents[i]['type'] in ['TEXI', 'TEX2']]
    textures = []
    for i in range(len(texi_blocks)):
        f.seek(it3_contents[texi_blocks[i]]['section_start_offset'])
        if it3_contents[texi_blocks[i]]['type'] == 'TEXI':
            it3_contents[texi_blocks[i]]['texture_name'] = f.read(36).split(b'\x00')[0].decode('ASCII')
        else: #'TEX2'
            length, = struct.unpack("<I", f.read(4))
            it3_contents[texi_blocks[i]]['texture_name'] = f.read(length).rstrip(b'\x00').decode('ASCII')
        print("Processing texture {0}".format(it3_contents[texi_blocks[i]]['texture_name']))
        start_offset = f.tell()
        it3_contents[texi_blocks[i]]["data"], texture = parse_texi_block(f)
        tex_block = {'name': it3_contents[texi_blocks[i]]['texture_name'], 'texture': texture}
        alpha_blocks = [x for x in it3_contents[texi_blocks[i]]["data"] if x['type'] == 'IALP']
        if len(alpha_blocks) > 0:
            tex_block['use_alpha'] = alpha_blocks[0]['data']['use_alpha']
        else:
            tex_block['use_alpha'] = 0
        f.seek(start_offset)
        tex_block['itp'] = f.read(it3_contents[texi_blocks[i]]['size'] - (start_offset - it3_contents[texi_blocks[i]]['section_start_offset']))
        textures.append(tex_block)
    return(it3_contents, textures)

def parse_it3 (f):
    file_length = f.seek(0,2)
    f.seek(0,0)
    contents = []
    info_section = ''
    while f.tell() < file_length:
        current_offset = f.tell()
        section_info = {}
        section_info["type"] = f.read(4).decode('ASCII')
        section_info["size"], = struct.unpack("<I",f.read(4))
        section_info["section_start_offset"] = f.tell()
        if section_info["type"] == 'INFO':
            section_info["data"] = parse_info_block(f)
            info_section = section_info["data"]["name"]
        else:
            section_info["info_name"] = info_section
        if section_info["type"] == 'RTY2':
            section_info["data"] = parse_rty2_block(f)
        elif section_info["type"] == 'RTY3':
            section_info["data"] = parse_rty3_block(f)
        elif section_info["type"] == 'LIG3':
            section_info["data"] = parse_lig3_block(f)
        elif section_info["type"] == 'INFY':
            section_info["data"] = parse_infy_block(f)
        elif section_info["type"] == 'INFZ':
            section_info["data"] = parse_infz_block(f)
        elif section_info["type"] == 'BBOX':
            section_info["data"] = parse_bbox_block(f)
        elif section_info["type"] == 'CHID':
            section_info["data"] = parse_chid_block(f)
        elif section_info["type"] == 'JNTV':
            section_info["data"] = parse_jntv_block(f)
        elif section_info["type"] == 'MAT4':
            section_info["data"] = parse_mat4_block(f)
        elif section_info["type"] == 'MAT6':
            section_info["data"] = parse_mat6_block(f)
        elif section_info["type"] == 'MATU':
            section_info["data"] = parse_matu_block(f)
        elif section_info["type"] == 'BON3':
            section_info["data"] = parse_bon3_block(f)
        #elif section_info["type"] == 'KAN7':
            #section_info["data"] = parse_kan7_block(f)
        contents.append(section_info)
        f.seek(section_info["section_start_offset"] + section_info["size"], 0) # Move forward to the next section
    return(contents)

def process_it3 (it3_filename, complete_maps = complete_vgmaps_default, preserve_gl_order = False, trim_for_gpu = False, always_write_itp = False, overwrite = False):
    print("Processing {0}".format(it3_filename))
    if os.path.exists(it3_filename[:-4]) and (os.path.isdir(it3_filename[:-4])) and (overwrite == False):
        if str(input(it3_filename[:-4] + " folder exists! Overwrite? (y/N) ")).lower()[0:1] == 'y':
            overwrite = True
    if (overwrite == True) or not os.path.exists(it3_filename[:-4]):
        with open(it3_filename, 'rb') as f:
            it3_contents = parse_it3(f)
            it3_contents, meshes = obtain_mesh_data(f, it3_contents, it3_filename,\
                preserve_gl_order = preserve_gl_order, trim_for_gpu = trim_for_gpu)
            it3_contents, textures = obtain_textures(f, it3_contents)
            if not os.path.exists(it3_filename[:-4]):
                os.mkdir(it3_filename[:-4])
        #with open(it3_filename[:-4] + '/container_info.json', 'wb') as f:
            #f.write(json.dumps(it3_contents, indent=4).encode("utf-8"))
        if not os.path.exists(it3_filename[:-4] + '/meshes'):
            os.mkdir(it3_filename[:-4] + '/meshes')
        material_json = {}
        for i in range(len(meshes)):
            material_block = {}
            rty_block = {}
            if len(meshes[i]["meshes"]) > 0:
                safe_filename = "".join([x if x not in "\\/:*?<>|" else "_" for x in meshes[i]["name"]])
                for j in range(len(meshes[i]["meshes"])):
                    write_fmt_ib_vb(meshes[i]["meshes"][j], it3_filename[:-4] +\
                        '/meshes/{0}_{1:02d}'.format(safe_filename, j),\
                        node_list = meshes[i]["node_list"], complete_maps = complete_maps)
                    if "material" in meshes[i]["meshes"][j] and type(meshes[i]["meshes"][j]["material"]) == dict:
                        material_block[meshes[i]["meshes"][j]["material"]["material_name"]] = \
                            {key:meshes[i]["meshes"][j]["material"][key] for key \
                            in meshes[i]["meshes"][j]["material"] if key != 'material_name'}
                if 'fmt_bitmask' in meshes[i]["meshes"][0]: # fmt_bitmask is the same for all submeshes
                    with open(it3_filename[:-4] + '/meshes/{0}'.format(safe_filename, j) + '.fmt_bitmask', 'wb') as f:
                        f.write(json.dumps({'fmt_bitmask': meshes[i]["meshes"][0]['fmt_bitmask']}, indent=4).encode("utf-8"))
            rty_blocks = [j for j in range(len(it3_contents)) if it3_contents[j]['type'] in ['RTY2', 'RTY3']\
                and it3_contents[j]['info_name'] == meshes[i]["name"]]
            material_json[meshes[i]["name"]] = {}
            if len(rty_blocks) > 0:
                rty_block = it3_contents[rty_blocks[0]]['data']
                rty_type = it3_contents[rty_blocks[0]]['type']
                material_json[meshes[i]["name"]]['{}_shader_assignment'.format(rty_type.lower())] = rty_block
            material_json[meshes[i]["name"]]['material_parameters'] = material_block
        with open(it3_filename[:-4] + '/materials_metadata.json', 'wb') as f2:
            f2.write(json.dumps(material_json, indent = 4).encode('utf-8'))
        print("Writing textures")
        use_alpha = {}
        for i in range(len(textures)):
            if not os.path.exists(it3_filename[:-4] + '/textures'):
                os.mkdir(it3_filename[:-4] + '/textures')
            safe_filename = "".join([x if x not in "\\/:*?<>|" else "_" for x in textures[i]["name"]])
            use_alpha[safe_filename] = textures[i]["use_alpha"]
            if len(textures[i]["texture"]) > 0:
                with open(it3_filename[:-4] + '/textures/{0}.dds'.format(safe_filename), 'wb') as f:
                    f.write(textures[i]["texture"])
            if always_write_itp == True or not len(textures[i]["texture"]) > 0:
                with open(it3_filename[:-4] + '/textures/{0}.itp'.format(safe_filename), 'wb') as f:
                    f.write(textures[i]["itp"])
            write_struct_to_json(use_alpha, it3_filename[:-4] + '/textures/__alpha_data')
    return

if __name__ == "__main__":
    # Set current directory
    if getattr(sys, 'frozen', False):
        os.chdir(os.path.dirname(sys.executable))
    else:
        os.chdir(os.path.abspath(os.path.dirname(__file__)))

    # If argument given, attempt to export from file in argument
    if len(sys.argv) > 1:
        import argparse
        parser = argparse.ArgumentParser()
        if complete_vgmaps_default == True:
            parser.add_argument('-p', '--partialmaps', help="Provide vgmaps with non-empty groups only", action="store_false")
        else:
            parser.add_argument('-c', '--completemaps', help="Provide vgmaps with entire mesh skeleton", action="store_true")
        parser.add_argument('-g', '--preserve_gl_order', help="Keep OpenGL index buffer format", action="store_true")
        parser.add_argument('-t', '--trim_for_gpu', help="Trim vertex buffer for GPU injection (3DMigoto)", action="store_true")
        parser.add_argument('-i', '--always_write_itp', help="Output raw ITP files even when writing DDS textures", action="store_true")
        parser.add_argument('-o', '--overwrite', help="Overwrite existing files", action="store_true")
        parser.add_argument('it3_filename', help="Name of it3 file to export from (required).")
        args = parser.parse_args()
        if complete_vgmaps_default == True:
            complete_maps = args.partialmaps
        else:
            complete_maps = args.completemaps
        if os.path.exists(args.it3_filename) and args.it3_filename[-4:].lower() == '.it3':
            process_it3(args.it3_filename, complete_maps = complete_maps, preserve_gl_order = args.preserve_gl_order, \
                trim_for_gpu = args.trim_for_gpu, always_write_itp = args.always_write_itp, overwrite = args.overwrite)
    else:
        it3_files = glob.glob('*.it3')
        for i in range(len(it3_files)):
            process_it3(it3_files[i])
