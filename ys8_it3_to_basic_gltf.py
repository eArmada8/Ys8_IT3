# Tool to convert Ys VIII models and animations in it3 format to glTF.  Not as useful as TwnKey's
# script, but is meant to be used as a research tool.
#
# Usage:  Run by itself without commandline arguments and it will convert it3 files that it finds.
#         Animations can only be extracted if the companion .mtb file is available.
#
# For command line options (including option to dump vertices), run:
# /path/to/python3 ys8_it3_to_basic_gltf.py --help
#
# Requires numpy.
# This can be installed by:
# /path/to/python3 -m pip install numpy
#
# Requires ys8_it3_export_assets.py and lib_fmtibvb.py, put in the same directory
#
# GitHub eArmada8/Ys8_IT3

try:
    import io, struct, sys, re, copy, os, glob, numpy, json
    from ys8_it3_export_assets import *
except ModuleNotFoundError as e:
    print("Python module missing! {}".format(e.msg))
    input("Press Enter to abort.")
    raise   

# Global variable
ani_fps = 30

def read_null_terminated_string (f):
    txt = b''
    while (ltr := f.read(1)) != b'\x00':
        txt += ltr
    return(txt.decode('utf-8'))

def read_mtb (f):
    f.seek(0,2)
    f_len = f.tell()
    f.seek(0,0)
    magic = read_null_terminated_string(f)
    if magic == 'YS7_MTD':
        ver = 8
        version, = struct.unpack("<I",f.read(4))
        if version >= 0x2000000:
            f.seek(8,1)
        if version == 0x10000000:
            ver = 9
        count1, = struct.unpack("<I",f.read(4))
        f.seek(count1*6 + 0x12, 1)
        ani_timings = []
        bones = []
        while f.tell() < f_len:
            sec_id, = struct.unpack("<H",f.read(2))
            if sec_id == 0x104:
                f.seek({8:0x40,9:0x60}[ver],1)
            elif sec_id == 0x110:
                f.seek({8:0x84,9:0xA4}[ver],1)
            elif sec_id == 0x107:
                f.seek({8:0x84,9:0xB4}[ver],1)
            elif sec_id == 0x102: # Names
                num_entries, size_entry = struct.unpack("<2I", f.read(8))
                for _ in range(num_entries):
                    ani = {'name': f.read(0x20).rstrip(b'\x00').decode('utf-8')}
                    ani['length'],ani['start'],ani['end'] = struct.unpack("<3I", f.read(12))
                    ani_timings.append(ani)
            elif sec_id in [0x10B, 0x11B, 0x11E, 0x11F, 0x120, 0x121]:
                num_entries, size_entry = struct.unpack("<2I", f.read(8))
                f.seek(num_entries * size_entry,1)
            elif sec_id == 0x108:
                num_entries, = struct.unpack("<I",f.read(4))
                for _ in range(num_entries):
                    f.seek(0x25,1) #0x20 + 1 + 4
                    size_entry, = struct.unpack("<I",f.read(4))
                    f.seek(size_entry,1)
            elif sec_id == 0x109:
                num_entries, = struct.unpack("<I",f.read(4))
                for _ in range(num_entries):
                    f.seek(4,1)
                    size_entry, = struct.unpack("<I",f.read(4))
                    f.seek(size_entry,1)
            elif sec_id == 0x10a: # From looking at c0010.mtb in Ys 9, may not work for Ys 8
                num_entries, = struct.unpack("<I",f.read(4))
                f.seek(num_entries*0x40,1)
            elif sec_id == 0x10d:
                num_entries, = struct.unpack("<I",f.read(4))
                f.seek(num_entries*0x1C,1)
            elif sec_id == 0x10f: # Bones
                num_entries, size_entry = struct.unpack("<2I", f.read(8))
                for _ in range(num_entries):
                    start = f.tell()
                    bones.append(read_null_terminated_string(f))
                    f.seek(start + size_entry,0)
            elif sec_id == 0x117:
                num_entries, = struct.unpack("<I",f.read(4))
                f.seek(num_entries*4+4,1)
            elif sec_id in [0x111, 0x112, 0x113, 0x114, 0x115, 0x116, 0x119, 0x11D]:
                size_entry, = struct.unpack("<I",f.read(4))
                if sec_id in [0x112, 0x119]:
                    f.seek(12,1)
                elif sec_id in [0x115, 0x11D]:
                    f.seek(4,1)
                f.seek(size_entry,1)
            elif sec_id in [0x11A,0x11C]:
                f.seek({0x11A:32, 0x11C:4}[sec_id],1)
            elif sec_id == 0x122:
                f.seek(12,1)
            else:
                print("Unknown section!  Fail!  Start: {0}, Section ID: {1}".format(f.tell()-2, hex(sec_id)))
                raise
        return(ani_timings, bones)
    else:
        return(False,False)

def split_animations_with_mtb (mtb_filename, ani_struct):
    with open(mtb_filename,'rb') as f:
        ani_timings, bones = read_mtb (f)
        inv_fps = 1.0 / ani_fps
        clips = []
        seen_names = set()
        for i in range(len(ani_timings)):
            if ani_timings[i]['end'] < ani_timings[i]['start']:
                continue # Not sure why these exist
            # There are duplicates, so add a suffix if needed
            base_name = ani_timings[i]['name']
            clip_name = base_name
            suffix = 0
            while clip_name in seen_names:
                clip_name = f"{base_name}_{suffix}"
                suffix += 1
            seen_names.add(clip_name)
            clips.append((clip_name, ani_timings[i]))
        starts = numpy.array([t['start'] for _, t in clips], dtype=numpy.int64)
        ends = numpy.array([t['end'] for _, t in clips], dtype=numpy.int64)
        ani_structs = [{'name': n, 'length': t['length'], 'data': []} for n, t in clips]
        for i in range(len(ani_struct)):
            inputs = ani_struct[i]['inputs'].astype(numpy.int64)
            lefts = numpy.searchsorted(inputs, starts, side='left')
            rights = numpy.searchsorted(inputs, ends, side='right')
            for j in range(len(clips)):
                ani_structs[j]['data'].append({
                    'bone': ani_struct[i]['bone'],
                    'type': ani_struct[i]['type'],
                    'inputs': (inputs[lefts[j]:rights[j]] - starts[j]) * inv_fps,
                    'outputs': ani_struct[i]['outputs'][lefts[j]:rights[j]]})
    return(ani_structs)

def convert_matrix_to_trs (matrix):
    scale = [numpy.linalg.norm(matrix[0:3]), numpy.linalg.norm(matrix[4:7]),\
        numpy.linalg.norm(matrix[8:11])]
    r_mtx = numpy.array([(matrix[0:3]/scale[0]).tolist(),\
        (matrix[4:7]/scale[1]).tolist(),\
        (matrix[8:11]/scale[2]).tolist()]) # Row-major
    # Enforce orthogonality of rotation matrix, Premelani W and Bizard P "Direction Cosine Matrix IMU: Theory" Diy Drone: Usa 1 (2009).
    if (error := numpy.dot(r_mtx[0],r_mtx[1])) != 0.0:
        vectors = [r_mtx[0]-(error/2)*r_mtx[1], r_mtx[1]-(error/2)*r_mtx[0]]
        vectors.append(numpy.cross(vectors[0], vectors[1]))
        r_mtx = numpy.array([x/numpy.linalg.norm(x) for x in vectors])
    # Adapted from Day M. "Converting a Rotation Matrix to a Quaternion." Insomniac Games (13 Jan 2015)
    if (r_mtx[2][2] < 0):
        if (r_mtx[0][0] > r_mtx[1][1]):
            t = 1 + r_mtx[0][0] - r_mtx[1][1] - r_mtx[2][2]
            q = numpy.array([t, r_mtx[0][1]+r_mtx[1][0], r_mtx[2][0]+r_mtx[0][2], r_mtx[1][2]-r_mtx[2][1]])
        else:
            t = 1 - r_mtx[0][0] + r_mtx[1][1] - r_mtx[2][2]
            q = numpy.array([r_mtx[0][1]+r_mtx[1][0], t, r_mtx[1][2]+r_mtx[2][1], r_mtx[2][0]-r_mtx[0][2]])
    else:
        if (r_mtx[0][0] < -r_mtx[1][1]):
            t = 1 - r_mtx[0][0] - r_mtx[1][1] + r_mtx[2][2]
            q = numpy.array([r_mtx[2][0]+r_mtx[0][2], r_mtx[1][2]+r_mtx[2][1], t, r_mtx[0][1]-r_mtx[1][0]])
        else:
            t = 1 + r_mtx[0][0] + r_mtx[1][1] + r_mtx[2][2]
            q = numpy.array([r_mtx[1][2]-r_mtx[2][1], r_mtx[2][0]-r_mtx[0][2], r_mtx[0][1]-r_mtx[1][0], t])
    q *= 0.5 / math.sqrt(t) #xyzw
    return(matrix[12:15], q.tolist(), scale) #TRS

# Swaps Y and Z axes and negates the new Z components for a -90° X rotation
def flip_matrix_up (m):
    return([(-m[idx] if negate else m[idx]) for idx, negate
        in [(0, False), (2, False), (1, True),  (3, False),
            (8, False), (10, False),(9, True),  (11, False),
            (4, True),  (6, True),  (5, False), (7, False),
            (12, False),(14, False),(13, True), (15, False)]])

def flip_node_up_for_gltf (node):
    # Grab the original transform
    if 'matrix' in node:
        node['matrix'] = flip_matrix_up(node['matrix'])
        return(node)
    else:
        t = node.get('translation', [0,0,0])
        r = node.get('rotation', [0,0,0,1])
        s = node.get('scale', [1,1,1])
    # Remove the original transform
    node.pop('matrix', None)
    node.pop('translation', None)
    node.pop('rotation', None)
    node.pop('scale', None)
    # Rotate the transform
    t = [t[0], t[2], -t[1]]
    r = [r[0], r[2], -r[1], r[3]] #xyzw
    s = [s[0], s[2], s[1]]
    # Write back the new transform
    if not t == [0,0,0]:
        node['translation'] = t
    if not r == [0,0,0,1]:
        node['rotation'] = r #xyzw
    if not s == [1,1,1]:
        node['scale'] = s
    return(node)

def flip_array_up (vector_array, path):
    vector_array = vector_array.reshape(-1, 4 if path == 'rotation' else 3)
    vector_array[:, [1, 2]] = vector_array[:, [2, 1]] # Swap Y and Z
    if path in ['translation', 'rotation']:
        vector_array[:, 2] *= -1.0 # Negate new Z
    return vector_array

def obtain_skeleton_data (it3_contents, it3_filename):
    nodes = [x for x in it3_contents if x['type'] == 'INFO']
    node_dict = {}
    if len(set([x['data']['name'] for x in nodes])) != len(nodes):
        print('Error: duplicate INFO names')
        return(False)
    node_dict = dict([(nodes[i]['data']['name'], i+1) for i in range(len(nodes))]) #root starts at 1
    chid_dict = dict([(x['info_name'], x['data']['children']) for x in it3_contents if x['type'] == 'CHID'])
    # Insert an empty node at the origin, since root starts at 1.
    base_node = [[1.0,0.0,0.0,0.0],[0.0,1.0,0.0,0.0],[0.0,0.0,1.0,0.0],[0.0,0.0,0.0,1.0]]
    node_blocks = [{'id': 0, 'name': it3_filename[:-4], 'rel_matrix': base_node, 'children':[1]}]
    for i in range(len(nodes)):
        node_block = {}
        node_block['id'] = node_dict[nodes[i]['data']['name']]
        node_block['name'] = nodes[i]['data']['name']
        node_block['rel_matrix'] = nodes[i]['data']['matrix']
        if node_block['name'] in chid_dict:
            node_block['children'] = [node_dict[x] for x in chid_dict[node_block['name']]]
        else:
            node_block['children'] = []
        node_blocks.append(node_block)
    for i in range(len(node_blocks)):
        if i == 0:
            node_blocks[i]['parentID'] = -1
            node_blocks[i]['matrix'] = node_blocks[i]['rel_matrix']
        else:
            parent = [x['id'] for x in node_blocks if i in x['children']]
            if len(parent) > 0:
                node_blocks[i]['parentID'] = parent[0]
            else:
                node_blocks[i]['parentID'] = 0
            node_blocks[i]['matrix'] = numpy.dot(numpy.array(node_blocks[i]['rel_matrix']),\
                numpy.array(node_blocks[node_blocks[i]['parentID']]['matrix'])).tolist()
    return(node_blocks)

# This only handles formats compatible with Ys8 MDL (Float, UINT, SNORM, UNORM)
def convert_format_for_gltf(dxgi_format):
    dxgi_format = dxgi_format.split('DXGI_FORMAT_')[-1]
    dxgi_format_split = dxgi_format.split('_')
    if len(dxgi_format_split) == 2:
        numtype = dxgi_format_split[1]
        vec_format = re.findall("[0-9]+",dxgi_format_split[0])
        vec_bits = int(vec_format[0])
        vec_elements = len(vec_format)
        accessor_type = ["SCALAR", "VEC2", "VEC3", "VEC4"][vec_elements-1]
        if numtype in ['SNORM', 'UNORM']:
            numtype = 'FLOAT'
        if numtype == 'FLOAT':
            componentType = 5126
            componentStride = vec_elements * 4
            dxgi_format = ['R32_FLOAT', 'R32G32_FLOAT', 'R32G32B32_FLOAT', 'R32G32B32A32_FLOAT'][vec_elements-1]
        elif numtype == 'UINT': # Bit-shifting 8, 16 and 32 into 0, 1 and 2
            componentType = [5121, 5123, 5125][vec_bits >> 4]
            componentStride = vec_elements * [1, 2, 4][vec_bits >> 4]
        return({'format': dxgi_format, 'componentType': componentType,\
            'componentStride': componentStride, 'accessor_type': accessor_type})
    else:
        return(False)

def convert_submesh_for_gltf(submesh, flip_axis = True):
    new_fmt = {'stride': '0', 'topology': submesh['fmt']['topology'], 'format': '', 'elements': []}
    new_ib = submesh['ib']
    new_vb = []
    stride = 0
    element_counter = 0
    new_semantics = {'BLENDWEIGHT': 'WEIGHTS', 'BLENDWEIGHTS': 'WEIGHTS', 'BLENDINDICES': 'JOINTS'}
    need_index = ['WEIGHTS', 'JOINTS', 'COLOR', 'TEXCOORD']
    need_fewer_values = {'POSITION': 3, 'NORMAL': 3, 'TEXCOORD': 2}
    has_axes = ['POSITION', 'NORMAL', 'TANGENT']
    normalize = ['NORMAL', 'TANGENT']
    truncated_dxgi = {2: 'R32G32_FLOAT', 3: 'R32G32B32_FLOAT'}
    semantics = [x['SemanticName'][:11] for x in submesh['fmt']['elements']]
    has_weights = True
    if 'BLENDWEIGHT' in semantics:
        wtidx = semantics.index('BLENDWEIGHT')
        if all([sum(x) < 1e-5 for x in submesh['vb'][wtidx]['Buffer']]):
            has_weights = False
    else:
        has_weights = False
    for i in range(len(submesh['fmt']['elements'])):
        if not submesh['fmt']['elements'][i]['SemanticName'] == 'UNKNOWN':
            new_element = {'id': '{0}'.format(element_counter), 'SemanticName': '',\
                'SemanticIndex': submesh['fmt']['elements'][i]['SemanticIndex'],\
                'Format': '', 'InputSlot': '0', 'AlignedByteOffset': '',\
                'InputSlotClass': 'per-vertex', 'InstanceDataStepRate': '0'}
            if submesh['fmt']['elements'][i]['SemanticName'] in new_semantics.keys():
                new_element['SemanticName'] = new_semantics[submesh['fmt']['elements'][i]['SemanticName']]
            else:
                new_element['SemanticName'] = submesh['fmt']['elements'][i]['SemanticName']
            if new_element['SemanticName'] in need_fewer_values.keys():
                dxgi_format = truncated_dxgi[need_fewer_values[new_element['SemanticName']]]
                buffer = [x[0:need_fewer_values[new_element['SemanticName']]] for x in submesh['vb'][i]["Buffer"]]
                if new_element['SemanticName'] in has_axes and flip_axis == True:# and has_weights:
                    buffer = [[x[0],x[2],-x[1]] for x in buffer]
                if new_element['SemanticName'] in normalize:
                    buffer = [(x/numpy.linalg.norm(x)).tolist() if numpy.linalg.norm(x) > 1e-5 else x for x in buffer]
                new_vb.append({"SemanticName": submesh['vb'][i]["SemanticName"],\
                    "SemanticIndex": submesh['vb'][i]["SemanticIndex"],\
                    "Buffer": buffer})
            else:
                dxgi_format = submesh['fmt']['elements'][i]['Format']
                buffer = list(submesh['vb'][i]['Buffer'])
                if new_element['SemanticName'] in has_axes and flip_axis == True: # and has_weights:
                    buffer = [[x[0],x[2],-x[1], x[3]] for x in buffer]
                if new_element['SemanticName'] in normalize:
                    for j in range(len(buffer)):
                        n_val = numpy.linalg.norm(buffer[j][0:3])
                        if n_val > 1e-5:
                            x = buffer[j]
                            buffer[j] = [x[0]/n_val, x[1]/n_val, x[2]/n_val, x[3]]
                new_vb.append({"SemanticName": submesh['vb'][i]["SemanticName"],\
                    "SemanticIndex": submesh['vb'][i]["SemanticIndex"],\
                    "Buffer": buffer})
            if new_element['SemanticName'] == 'WEIGHTS':
                weight_sums = [sum(x) for x in new_vb[-1]["Buffer"]]
                new_vb[-1]["Buffer"] = [[x/weight_sums[i] if weight_sums[i] > 0.0 else x for x in new_vb[-1]["Buffer"][i]] for i in range(len(new_vb[-1]["Buffer"]))]
            new_info = convert_format_for_gltf(dxgi_format)
            new_element['Format'] = new_info['format']
            if new_element['SemanticName'] in need_index:
                new_element['SemanticName'] = new_element['SemanticName'] + '_' + new_element['SemanticIndex']
            new_element['AlignedByteOffset'] = stride
            new_element['componentType'] = new_info['componentType']
            new_element['componentStride'] = new_info['componentStride']
            new_element['accessor_type'] = new_info['accessor_type']
            new_fmt['elements'].append(new_element)
            stride += new_info['componentStride']
            element_counter += 1
    index_fmt = convert_format_for_gltf(submesh['fmt']['format'])
    new_fmt['format'] = index_fmt['format']
    new_fmt['componentType'] = index_fmt['componentType']
    new_fmt['componentStride'] = index_fmt['componentStride']
    new_fmt['accessor_type'] = index_fmt['accessor_type']
    new_fmt['stride'] = stride
    return({'fmt': new_fmt, 'ib': new_ib, 'vb': new_vb})

def local_to_global_bone_indices(mesh_index, mesh_struct, skel_struct):
    local_node_dict = {}
    for i in range(len(mesh_struct[mesh_index]["node_list"])):
        local_node_dict[i] = mesh_struct[mesh_index]["node_list"][i]
    global_node_dict = {}
    for key in local_node_dict:
        global_node_dict[key] = [x for x in skel_struct if x['name'] == local_node_dict[key]][0]['id']
    return(global_node_dict)

def generate_materials(gltf_data, it3_contents):
    mat_blocks = [i for i in range(len(it3_contents)) if it3_contents[i]['type'] in ['MAT4','MAT6','MATU']]
    images = sorted(list(set([x['name'] for y in [x['textures'] for y in [x for y in mat_blocks for x in [it3_contents[y]['data']]] for x in y] for x in y])))
    images = [x for x in images if not x == '']
    gltf_data['images'] = [{'uri':'textures/{}.png'.format(x)} for x in images]
    material_lookup = {}
    for i in range(len(mat_blocks)):
        info_name = it3_contents[mat_blocks[i]]['info_name']
        for j in range(len(it3_contents[mat_blocks[i]]['data'])):
            material = {}
            material['name'] = it3_contents[mat_blocks[i]]['data'][j]['material_name']
            add_textures = False
            if it3_contents[mat_blocks[i]]['type'] in ['MAT6','MATU']:
                for k in range(len(it3_contents[mat_blocks[i]]['data'][j]['textures'])):
                    add_texture = False
                    if it3_contents[mat_blocks[i]]['data'][j]['textures'][k]['name'] == '':
                        continue
                    sampler = { 'wrapS': {0:10497,1:33071,2:33648}[it3_contents[mat_blocks[i]]['data'][j]['textures'][k]['flags'][2]],\
                        'wrapT': {0:10497,1:33071,2:33648}[it3_contents[mat_blocks[i]]['data'][j]['textures'][k]['flags'][3]] }
                    texture = { 'source': images.index(it3_contents[mat_blocks[i]]['data'][j]['textures'][k]['name']), 'sampler': len(gltf_data['samplers']) }
                    if k == 0:
                        material['pbrMetallicRoughness']= { 'baseColorTexture' : { 'index' : len(gltf_data['textures']), 'texCoord': 0 },\
                            'metallicFactor' : 0.0, 'roughnessFactor' : 1.0 }
                        add_texture, add_textures = True, True
                    elif it3_contents[mat_blocks[i]]['data'][j]['textures'][k]['name'] == it3_contents[mat_blocks[i]]['data'][j]['textures'][0]['name']+'n':
                        material['normalTexture'] =  { 'index' : len(gltf_data['textures']), 'texCoord': 0 }
                        add_texture, add_textures = True, True
                    if add_texture == True:
                        gltf_data['samplers'].append(sampler)
                        gltf_data['textures'].append(texture)
            else: # MAT4
                if (len(it3_contents[mat_blocks[i]]['data'][j]['textures']) > 0
                        and it3_contents[mat_blocks[i]]['data'][j]['textures'][0]['name']):
                    sampler = { 'wrapS': 10497, 'wrapT': 10497 } # Figure this out later
                    texture = { 'source': images.index(it3_contents[mat_blocks[i]]['data'][j]['textures'][0]['name']), 'sampler': len(gltf_data['samplers']) }
                    material['pbrMetallicRoughness']= { 'baseColorTexture' : { 'index' : len(gltf_data['textures']), 'texCoord': 0 },\
                        'metallicFactor' : 0.0, 'roughnessFactor' : 1.0 }
                    add_textures = True
                    gltf_data['samplers'].append(sampler)
                    gltf_data['textures'].append(texture)
            if add_textures == True:
                material['alphaMode'] = 'MASK' # Not optimal since clearly some models use some form of alpha blending, but this will have to do.
            material_lookup[(info_name, material['name'])] = len(gltf_data['materials'])
            gltf_data['materials'].append(material)
    return(gltf_data, material_lookup)

def write_model_glTF (filename, it3_contents, mesh_struct, skel_struct, flip_axis = True,
        render_non_skel_meshes = False, write_glb = True):
    gltf_data = {}
    gltf_data['asset'] = { 'version': '2.0' }
    gltf_data['accessors'] = []
    gltf_data['bufferViews'] = []
    gltf_data['buffers'] = []
    gltf_data['meshes'] = []
    gltf_data['materials'] = []
    gltf_data['nodes'] = []
    gltf_data['samplers'] = []
    gltf_data['scenes'] = [{}]
    gltf_data['scenes'][0]['nodes'] = [0]
    gltf_data['scene'] = 0
    gltf_data['skins'] = []
    gltf_data['textures'] = []
    giant_buffer = bytes()
    buffer_view = 0
    gltf_data, material_lookup = generate_materials(gltf_data, it3_contents)
    missing_textures = [x['uri'] for x in gltf_data['images'] if not os.path.exists(x['uri'])]
    if len(missing_textures) > 0:
        print("Warning:  The following textures were not found:")
        for texture in missing_textures:
            print("{}".format(texture))
    vpax_blocks = [i for i in range(len(it3_contents)) if it3_contents[i]['type'] in ['VPA7', 'VPA8', 'VPA9', 'VPAX', 'VP11', 'VPAU']]
    for i in range(len(skel_struct)):
        node = {'children': skel_struct[i]['children'], 'name': skel_struct[i]['name'],\
            'matrix': [x for y in numpy.array(skel_struct[i]['rel_matrix']).tolist() for x in y]}
        if flip_axis == True:
            node = flip_node_up_for_gltf(node)
        gltf_data['nodes'].append(node)
    for i in range(len(gltf_data['nodes'])):
        if len(gltf_data['nodes'][i]['children']) == 0:
            del(gltf_data['nodes'][i]['children'])
    for i in range(len(mesh_struct)): # Mesh
        mesh_rty2 = [j for j in range(len(it3_contents)) if it3_contents[j]['type'] in ['RTY2', 'RTY3']
            and it3_contents[j]['info_name'] == it3_contents[vpax_blocks[i]]['info_name']][0]
        rty2_setting = it3_contents[mesh_rty2]['data']['material_variant']
        primitives = []
        mesh_node = [j for j in range(len(gltf_data['nodes']))\
            if gltf_data['nodes'][j]['name'] == mesh_struct[i]["name"]][0]
        mesh_has_weights = False
        if rty2_setting != 8 or render_non_skel_meshes == True: # Node list should always have at least one node, even non-skeletal
            for j in range(len(mesh_struct[i]["meshes"])): # Submesh
                this_mesh_has_weights = True
                print("Processing {0} submesh {1}...".format(mesh_struct[i]["name"], j))
                submesh = convert_submesh_for_gltf(mesh_struct[i]["meshes"][j], flip_axis)
                gltf_fmt = submesh['fmt']
                primitive = {"attributes":{}}
                vb_stream = io.BytesIO()
                write_vb_stream(submesh['vb'], vb_stream, gltf_fmt, e='<', interleave = False)
                block_offset = len(giant_buffer)
                for element in range(len(gltf_fmt['elements'])):
                    primitive["attributes"][gltf_fmt['elements'][element]['SemanticName']]\
                        = len(gltf_data['accessors'])
                    gltf_data['accessors'].append({"bufferView" : buffer_view,\
                        "componentType": gltf_fmt['elements'][element]['componentType'],\
                        "count": len(submesh['vb'][element]['Buffer']),\
                        "type": gltf_fmt['elements'][element]['accessor_type']})
                    if gltf_fmt['elements'][element]['SemanticName'] == 'POSITION':
                        gltf_data['accessors'][-1]['max'] =\
                            [max([x[0] for x in submesh['vb'][element]['Buffer']]),\
                             max([x[1] for x in submesh['vb'][element]['Buffer']]),\
                             max([x[2] for x in submesh['vb'][element]['Buffer']])]
                        gltf_data['accessors'][-1]['min'] =\
                            [min([x[0] for x in submesh['vb'][element]['Buffer']]),\
                             min([x[1] for x in submesh['vb'][element]['Buffer']]),\
                             min([x[2] for x in submesh['vb'][element]['Buffer']])]
                    gltf_data['bufferViews'].append({"buffer": 0,\
                        "byteOffset": block_offset,\
                        "byteLength": len(submesh['vb'][element]['Buffer']) *\
                        gltf_fmt['elements'][element]['componentStride'],\
                        "target" : 34962})
                    block_offset += len(submesh['vb'][element]['Buffer']) *\
                        gltf_fmt['elements'][element]['componentStride']
                    buffer_view += 1
                    if gltf_fmt['elements'][element]['SemanticName'] == 'WEIGHTS_0':
                        if not all([sum(x) < 1e-5 for x in submesh['vb'][element]['Buffer']]):
                            mesh_has_weights = True
                        else:
                            this_mesh_has_weights = False
                if this_mesh_has_weights == False:
                    if 'JOINTS_0' in primitive["attributes"]:
                        del(primitive["attributes"]['JOINTS_0'])
                    del(primitive["attributes"]['WEIGHTS_0'])
                vb_stream.seek(0)
                giant_buffer += vb_stream.read()
                vb_stream.close()
                del(vb_stream)
                ib_stream = io.BytesIO()
                write_ib_stream(submesh['ib'], ib_stream, gltf_fmt, e='<')
                # IB is 16-bit so can be misaligned, unlike VB (which only has 32-, 64- and 128-bit types in Kuro)
                while (ib_stream.tell() % 4) > 0:
                    ib_stream.write(b'\x00')
                primitive["indices"] = len(gltf_data['accessors'])
                gltf_data['accessors'].append({"bufferView" : buffer_view,\
                    "componentType": gltf_fmt['componentType'],\
                    "count": len([index for triangle in submesh['ib'] for index in triangle]),\
                    "type": gltf_fmt['accessor_type']})
                gltf_data['bufferViews'].append({"buffer": 0,\
                    "byteOffset": len(giant_buffer),\
                    "byteLength": ib_stream.tell(),\
                    "target" : 34963})
                buffer_view += 1
                ib_stream.seek(0)
                giant_buffer += ib_stream.read()
                ib_stream.close()
                del(ib_stream)
                primitive["mode"] = 4 #TRIANGLES
                submesh_material = mesh_struct[i]["meshes"][j]['material']
                if isinstance(submesh_material, dict) and \
                        (mesh_struct[i]["name"], submesh_material['material_name']) in material_lookup:
                    primitive["material"] = material_lookup[(mesh_struct[i]["name"], submesh_material['material_name'])]
                primitives.append(primitive)
                del(submesh)
            gltf_data['nodes'][mesh_node]['mesh'] = len(gltf_data['meshes'])
            gltf_data['meshes'].append({"primitives": primitives, "name": mesh_struct[i]["name"]})
            if (len(mesh_struct[i]["node_list"]) > 0) and (len(mesh_struct[i]["meshes"]) > 0) and mesh_has_weights:
                global_node_dict = local_to_global_bone_indices(i, mesh_struct, skel_struct)
                gltf_data['nodes'][mesh_node]['skin'] = len(gltf_data['skins'])
                inv_mtx_buffer = bytes()
                for k in global_node_dict:
                    inv_bind_mtx = [num for row in numpy.linalg.inv(numpy.array(skel_struct[global_node_dict[k]]['matrix'])).tolist() for num in row]
                    inv_bind_mtx = [round(x,15) for x in inv_bind_mtx]
                    if flip_axis == True:
                        inv_bind_mtx = flip_matrix_up(inv_bind_mtx)
                    inv_mtx_buffer += struct.pack("<16f", *inv_bind_mtx)
                gltf_data['skins'].append({"inverseBindMatrices": len(gltf_data['accessors']), "joints": list(global_node_dict.values())})
                gltf_data['accessors'].append({"bufferView" : buffer_view,\
                    "componentType": 5126,\
                    "count": len(global_node_dict),\
                    "type": "MAT4"})
                gltf_data['bufferViews'].append({"buffer": 0,\
                    "byteOffset": len(giant_buffer),\
                    "byteLength": len(inv_mtx_buffer)})
                buffer_view += 1
                giant_buffer += inv_mtx_buffer
    gltf_data['buffers'].append({"byteLength": len(giant_buffer)})
    if write_glb == True:
        with open(filename[:-4]+'.glb', 'wb') as f:
            jsondata = json.dumps(gltf_data).encode('utf-8')
            jsondata += b' ' * (4 - len(jsondata) % 4)
            f.write(struct.pack('<III', 1179937895, 2, 12 + 8 + len(jsondata) + 8 + len(giant_buffer)))
            f.write(struct.pack('<II', len(jsondata), 1313821514))
            f.write(jsondata)
            f.write(struct.pack('<II', len(giant_buffer), 5130562))
            f.write(giant_buffer)
    else:
        gltf_data['buffers'][0]["uri"] = filename[:-4]+'.bin'
        with open(filename[:-4]+'.bin', 'wb') as f:
            f.write(giant_buffer)
        with open(filename[:-4]+'.gltf', 'wb') as f:
            f.write(json.dumps(gltf_data, indent=4).encode("utf-8"))

def write_ani_glTF_base (skel_struct, flip_axis = True):
    gltf_data = {}
    gltf_data['asset'] = { 'version': '2.0' }
    gltf_data['accessors'] = []
    gltf_data['animations'] = [{ 'channels': [], 'samplers': [] }]
    gltf_data['bufferViews'] = []
    gltf_data['buffers'] = []
    gltf_data['nodes'] = []
    gltf_data['scenes'] = [{}]
    gltf_data['scenes'][0]['nodes'] = [0]
    gltf_data['scene'] = 0
    gltf_data['skins'] = []
    for i in range(len(skel_struct)):
        t,r,s = convert_matrix_to_trs([x for y in numpy.array(skel_struct[i]['rel_matrix']).tolist() for x in y])
        g_node = {'children': skel_struct[i]['children'], 'name': skel_struct[i]['name']}
        if not t == [0.0, 0.0, 0.0]:
            g_node['translation'] = t
        if not r == [0.0, 0.0, 0.0, 1.0]:
            g_node['rotation'] = r
        if not s == [1.0, 1.0, 1.0]:
            g_node['scale'] = s
        if flip_axis == True:
            g_node = flip_node_up_for_gltf(g_node)
        gltf_data['nodes'].append(g_node)
    for i in range(len(gltf_data['nodes'])):
        if len(gltf_data['nodes'][i]['children']) == 0:
            del(gltf_data['nodes'][i]['children'])
    skin = {}
    skin['skeleton'] = 0
    joints = [i for i in range(len(gltf_data['nodes'])) if i != 0]
    if len(joints) > 0:
        skin['joints'] = joints
    gltf_data['skins'].append(skin)
    return (gltf_data)

def write_ani_glTF (gltf_data, filename, ani_struct = [], write_glb = True, flip_axis = True):
    giant_buffer = bytes()
    buffer_view = 0
    node_dict = {gltf_data['nodes'][j]['name']:j for j in range(len(gltf_data['nodes']))}
    for i in range(len(ani_struct['data'])):
        if ani_struct['data'][i]['type'] in [0,1,2]:
            if ani_struct['data'][i]['bone'] in node_dict.keys() and len(ani_struct['data'][i]['inputs']) > 0:
                sampler = { 'input': len(gltf_data['accessors']), 'interpolation': 'LINEAR', 'output':  len(gltf_data['accessors'])+1 }
                channel = { 'sampler': len(gltf_data['animations'][0]['samplers']),\
                    'target': { 'node': node_dict[ani_struct['data'][i]['bone']],\
                    'path': {0:'translation',1:'rotation',2:'scale'}[ani_struct['data'][i]['type']] } }
                ani_inputs = ani_struct['data'][i]['inputs']
                gltf_data['accessors'].append({"bufferView" : len(gltf_data['bufferViews']),\
                    "componentType": 5126,\
                    "count": len(ani_inputs),\
                    "type": 'SCALAR',\
                    "max": [max(ani_inputs)], "min": [min(ani_inputs)]})
                input_buffer = numpy.array(ani_inputs, dtype='float32').tobytes()
                gltf_data['bufferViews'].append({"buffer": 0,\
                    "byteOffset": len(giant_buffer),\
                    "byteLength": len(input_buffer)})                    
                giant_buffer += input_buffer
                gltf_data['accessors'].append({"bufferView" : len(gltf_data['bufferViews']),\
                    "componentType": 5126,\
                    "count": len(ani_struct['data'][i]['outputs']),\
                    "type": {0:'VEC3', 1:'VEC4', 2:'VEC3'}[ani_struct['data'][i]['type']]})
                output_array = numpy.array(ani_struct['data'][i]['outputs'],dtype='float32')
                if flip_axis == True:
                    output_array = flip_array_up(output_array,
                        {0:'translation',1:'rotation',2:'scale'}[ani_struct['data'][i]['type']])
                output_buffer = output_array.tobytes()
                gltf_data['bufferViews'].append({"buffer": 0,\
                    "byteOffset": len(giant_buffer),\
                    "byteLength": len(output_buffer)})                    
                giant_buffer +=output_buffer
                gltf_data['animations'][0]['channels'].append(channel)
                gltf_data['animations'][0]['samplers'].append(sampler)
    gltf_data['buffers'].append({"byteLength": len(giant_buffer)})
    if write_glb == True:
        with open(filename[:-4] + '_' + ani_struct['name'] +'.glb', 'wb') as f:
            jsondata = json.dumps(gltf_data).encode('utf-8')
            jsondata += b' ' * (4 - len(jsondata) % 4)
            f.write(struct.pack('<III', 1179937895, 2, 12 + 8 + len(jsondata) + 8 + len(giant_buffer)))
            f.write(struct.pack('<II', len(jsondata), 1313821514))
            f.write(jsondata)
            f.write(struct.pack('<II', len(giant_buffer), 5130562))
            f.write(giant_buffer)
    else:
        gltf_data['buffers'][0]["uri"] = filename[:-4] + '_' + ani_struct['name']+'.bin'
        with open(filename[:-4] + '_' + ani_struct['name'] +'.bin', 'wb') as f:
            f.write(giant_buffer)
        with open(filename[:-4] + '_' + ani_struct['name'] +'.gltf', 'wb') as f:
            f.write(json.dumps(gltf_data, indent=4).encode("utf-8"))

def process_it3 (it3_filename, flip_axis = True, render_non_skel_meshes = False, overwrite = False, write_glb = True):
    print("Processing {0}...".format(it3_filename))
    with open(it3_filename, "rb") as f:
        it3_contents = parse_it3(f)
        it3_contents, mesh_struct = obtain_mesh_data(f, it3_contents, it3_filename, preserve_gl_order = False, trim_for_gpu = True)
        full_ani_struct = obtain_animation_data(f, it3_contents)
    skel_struct = obtain_skeleton_data(it3_contents, it3_filename)
    if skel_struct == False:
        print('Error: duplicate INFO names, corrupt IT3.  Skipping file...')
        return
    if (os.path.exists(it3_filename[:-4] + '.gltf')  or os.path.exists(it3_filename[:-4] + '.glb')) and (overwrite == False):
        if str(input(it3_filename[:-4] + ".gltf exists! Overwrite? (y/N) ")).lower()[0:1] == 'y':
            overwrite = True
    if (overwrite == True) or not (os.path.exists(it3_filename[:-4] + '.gltf') or os.path.exists(it3_filename[:-4] + '.glb')):
        if len(mesh_struct) > 0:
            write_model_glTF(it3_filename, it3_contents, mesh_struct, skel_struct, flip_axis, render_non_skel_meshes, write_glb)
        if len(full_ani_struct) > 0:
            print("Processing animations...".format(it3_filename[:-4]+'.mtb'))
            if os.path.exists(it3_filename[:-4]+'.mtb'):
                print("Splitting animations using {}...".format(it3_filename[:-4]+'.mtb'))
                ani_structs = split_animations_with_mtb(it3_filename[:-4]+'.mtb', full_ani_struct)
                gltf_base_data = write_ani_glTF_base(skel_struct, flip_axis)
                for ani_struct in ani_structs:
                    write_ani_glTF(copy.deepcopy(gltf_base_data), it3_filename, ani_struct, write_glb, flip_axis)
            else:
                print("Missing animation script {0}!  If the .mtb file is available, rename it to {0} to process.".format(
                    os.path.basename(it3_filename[:-4]+'.mtb')))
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
        parser.add_argument('-n', '--no_axis_flip', help="Keep Z up", action="store_false")
        parser.add_argument('-r', '--render_no_skel', help="Render meshes without weights", action="store_true")
        parser.add_argument('-t', '--textformat', help="Write gltf instead of glb", action="store_false")
        parser.add_argument('-o', '--overwrite', help="Overwrite existing files", action="store_true")
        parser.add_argument('it3_filename', help="Name of it3 file to process.")
        args = parser.parse_args()
        if os.path.exists(args.it3_filename) and args.it3_filename[-4:].lower() == '.it3':
            process_it3(args.it3_filename, flip_axis = args.no_axis_flip, render_non_skel_meshes = args.render_no_skel,
                write_glb = args.textformat, overwrite = args.overwrite)
    else:
        it3_files = glob.glob('*.it3')
        for i in range(len(it3_files)):
            process_it3(it3_files[i])
